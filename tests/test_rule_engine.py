"""Tests for V3.1 BusinessRuleEngine (6+2 businesses, MOS >= baseline, objective entitlements, 3GPP Option 2)."""

from __future__ import annotations

from src.pipeline.config import load_config
from src.pipeline.rule_engine import BusinessRuleEngine


def _engine() -> BusinessRuleEngine:
    return BusinessRuleEngine(load_config()["business_rules"])


def test_mos_non_key_business_returns_none() -> None:
    eng = _engine()
    assert eng.evaluate_mos({"bitrate_kbps": 10000, "rtt_ms": 80}, "download") is None
    assert eng.evaluate_mos({"rtt_ms": 50}, "browsing") is None


def test_game_business_forbids_resolution_and_computes_p5_mos() -> None:
    eng = _engine()
    bad_errs = eng.validate_kqi("game", {"resolution": 1080, "rtt_ms": 30, "jitter_ms": 8, "loss_ratio": 0.001})
    assert any("UNEXPECTED_RESOLUTION" in e for e in bad_errs)

    missing_jitter = eng.validate_kqi("game", {"resolution": None, "rtt_ms": 30, "loss_ratio": 0.001})
    assert any("MISSING_REQUIRED_KQI:game.jitter_ms" in e for e in missing_jitter)

    good = {"resolution": None, "rtt_ms": 30, "jitter_ms": 8, "loss_ratio": 0.001, "stall_ratio": 0.01}
    assert eng.validate_kqi("game", good) == []
    mos = eng.evaluate_mos(good, "game")
    assert mos is not None and 4.0 <= mos <= 5.0


def test_short_video_and_voice_voip_per_category_required_kqi() -> None:
    eng = _engine()
    assert eng.required_kqi_for("short_video") == ["buffer_ms", "rtt_ms"]
    assert eng.validate_kqi("short_video", {"resolution": 720, "buffer_ms": 600, "rtt_ms": 60}) != []
    assert eng.validate_kqi("short_video", {"resolution": None, "buffer_ms": 600, "rtt_ms": 60, "bitrate_kbps": 2500}) == []

    assert eng.required_kqi_for("voip", "语音通话") == ["rtt_ms", "loss_ratio"]
    assert eng.validate_kqi("voip", {"resolution": None, "rtt_ms": 40, "loss_ratio": 0.001}, sub_service="语音通话") == []
    assert eng.required_kqi_for("voip", "视频通话") == ["resolution", "rtt_ms"]


def test_normal_package_over_tier_request_gets_legal_alternative_meeting_baseline() -> None:
    eng = _engine()
    over_kqi = {"resolution": 2160, "bitrate_kbps": 12000, "rtt_ms": 15, "loss_ratio": 0.0005, "stall_ratio": 0.0}
    chk = eng.check_package_compliance("normal", "video", over_kqi)
    assert chk["compliant"] is False
    assert chk["suggested_kqi"]["resolution"] <= 1080
    assert eng.validate_kqi("video", chk["suggested_kqi"]) == []
    assert chk["suggested_mos"] >= eng.package_baseline("normal")


def test_next_lower_resolution_and_3gpp_option2_builder() -> None:
    eng = _engine()
    assert eng.next_lower_resolution("video", 1080) == 720
    assert eng.next_lower_resolution("meeting", 720) == 360
    assert eng.next_lower_resolution("game", None) is None

    opt2 = eng.build_3gpp_intent_option2(
        intent_id="USER_001_T01",
        issuer_id="USER_001",
        app_id="tencentmeeting",
        sub_service="会议",
        start_time="19:00",
        end_time="20:00",
        duration_min=60,
        kqi={"resolution": 720, "bitrate_kbps": 4000, "rtt_ms": 35, "loss_ratio": 0.0008, "stall_ratio": 0.01},
        priority=2,
        allocation_mode="CN_dynamic",
    )
    assert opt2["intent_standard"] == "3GPP_6G_Intent_Option2"
    assert opt2["intent_id_allocation"] == "CN_dynamic"
    assert opt2["metadata"]["issuer_owner"] == "UE:USER_001"
    assert opt2["execution"]["target"]["resolution_p"] == 720


def test_app_catalog_sub_services_aligned_with_whitelist() -> None:
    eng = _engine()
    canonical = {"开直播", "看直播", "视频", "短视频", "会议", "游戏", "云游戏", "视频通话", "语音通话", "大文件传输"}
    for app_id, spec in eng.apps.items():
        for sub in spec.get("sub_services") or []:
            assert sub in canonical, f"Non-whitelist sub_service on {app_id}: {sub}"
    assert eng.resolve_business_id("douyin_live", "看直播") == "video"
    assert eng.resolve_business_id("douyin_live", "短视频") == "short_video"
    assert eng.resolve_business_id("bilibili_vod", "开直播") == "openlive"
