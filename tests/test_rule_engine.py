"""Tests for game_solving-aligned BusinessRuleEngine (6+2 businesses, KQI bounds, P1-P5 MOS)."""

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
    bad_errs = eng.validate_kqi("game", {"resolution": 1080, "rtt_ms": 30, "loss_ratio": 0.001})
    assert any("UNEXPECTED_RESOLUTION" in e for e in bad_errs)

    good = {"resolution": None, "rtt_ms": 30, "loss_ratio": 0.001, "stall_ratio": 0.01}
    assert eng.validate_kqi("game", good) == []
    mos = eng.evaluate_mos(good, "game")
    assert mos is not None and 4.0 <= mos <= 5.0


def test_normal_package_over_tier_request_gets_legal_alternative() -> None:
    eng = _engine()
    over_kqi = {"resolution": 2160, "bitrate_kbps": 12000, "rtt_ms": 15, "loss_ratio": 0.0005, "stall_ratio": 0.0}
    chk = eng.check_package_compliance("normal", "video", over_kqi)
    assert chk["compliant"] is False
    assert chk["suggested_kqi"]["resolution"] <= 1080
    assert eng.validate_kqi("video", chk["suggested_kqi"]) == []
    assert chk["suggested_mos"] <= chk["package_max_mos_allowance"] + 1e-6
