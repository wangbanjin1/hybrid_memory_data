"""Unit tests for the 5-stage hierarchical planner (positive + negative back-validation cases)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from src.assessment_plan.hierarchical_planner import (
    plan_hierarchical_sample,
    validate_hierarchical_sample,
)


def _flagship_spec():
    return {
        "sample_id": "T_FLAGSHIP_V3",
        "title": "五阶段旗舰测试样本",
        "scene_goal": "验证无硬编码匹配、周期保真、统一门槛、多业务双对象与8项反向校验",
        "seed": 411,
        "profile": {"activity": "medium", "pool": "regular", "min_ttl_days": 4},
        "capacity": {"events": 20, "days": 35, "requests": 5, "ratio": 0.4},
        "storyline": {
            "history_scope": "已有",
            "span_days": 35,
            "has_side_track": True,
            "has_noise_track": True,
            "period": "周",
            "main_repeats": 5,
            "side_period": "周",
            "side_repeats": 4,
            "change_mode": "明确修改",
            "change_term": "限期",
            "change_scope": "单一场景",
            "pref_scope": "时段与地点组合",
            "noise_anomaly": "短单",
            "evidence_source": "对话与单据",
        },
        "tracks": {"main_app": "tencentmeeting", "side_app": "douyin", "noise_app": "wangzherongyao"},
        "candidate_request_slots": [
            {"slot_kind": "independent_multi", "app1": "weixin", "app2": "baidu_netdisk"},
            {"slot_kind": "reuse_main"},
            {"slot_kind": "override_main"},
            {"slot_kind": "reuse_side"},
            {"slot_kind": "clarify_unseen", "app1": "bilibili"},
        ],
    }


def test_flagship_5stage_auto_matching_cadence_and_unified_thresholds():
    s1 = plan_hierarchical_sample(_flagship_spec())
    s2 = plan_hierarchical_sample(_flagship_spec())
    assert s1 == s2
    val = s1["validation"]
    assert val["passed"] is True, val["errors"]
    # Exact weekly cadence preserved on both main (5 repeats -> 4 gaps of 7d) and side (4 repeats -> 3 gaps of 7d)
    assert val["periodic_cadence_gaps"]["主线"] == [7, 7, 7, 7]
    assert val["periodic_cadence_gaps"]["支线"] == [7, 7, 7]
    # Both main and side legitimately formed non-empty baselines under unified C/H rules
    assert s1["stage4_memory_truth"]["final_by_track"]["TRACK_MAIN"]["有效基线"] != "空"
    assert s1["stage4_memory_truth"]["final_by_track"]["TRACK_SIDE"]["有效基线"] != "空"
    # Multi-business independent request genuinely has 2 business objects
    ind_multi = s1["eval_samples"]["independent_requests"][0]
    assert len(ind_multi["business_scene"]["业务对象"]["业务对象列表"]) == 2
    assert ind_multi["expected_retrieval"] == []
    # Explicit override does NOT force retrieving old preference
    override_reqs = [r for r in s1["eval_samples"]["cross_session_requests"] if r["task_id"] == "F2_NEG_EXPLICIT_OVERRIDE"]
    assert len(override_reqs) == 1
    assert "可选召回" in override_reqs[0]["retrieval_policy"]
    # Ticket-only events have zero interaction
    for ev in s1["stage4_history_events"]:
        if ev["channel"] == "仅网元单据":
            assert ev["interaction"] is None


def test_infeasible_1day_monthly_cycle_strictly_rejected():
    """Reproduces the extreme invalid combination: 1-day span + monthly cycle + 1 repeat."""
    spec = {
        "sample_id": "T_BAD_SPAN",
        "title": "极端非法跨度反例",
        "scene_goal": "1天跨度+月级周期+重复1次必须被拒绝，绝不悄悄拉长跨度",
        "seed": 411,
        "profile": {"activity": "medium", "pool": "regular"},
        "capacity": {"events": 10, "days": 1, "requests": 1, "ratio": 1.0},
        "storyline": {
            "history_scope": "已有",
            "span_days": 1,
            "has_side_track": False,
            "has_noise_track": False,
            "period": "月",
            "main_repeats": 1,
            "require_periodic_habit": True,
            "change_mode": "保持",
        },
        "tracks": {"main_app": "tencentmeeting"},
        "candidate_request_slots": [{"slot_kind": "reuse_main"}],
    }
    s = plan_hierarchical_sample(spec)
    assert s["validation"]["passed"] is False
    assert any("跨度" in e or "周期重复次数不足" in e for e in s["validation"]["errors"])


def test_backvalidation_catches_p3_mismatch_empty_baseline_and_single_biz():
    valid = plan_hierarchical_sample(_flagship_spec())
    assert valid["validation"]["passed"] is True

    # 1. Tamper P3 on clarify task -> planner.matches() back-validation must catch it
    bad_p3 = copy.deepcopy(valid)
    clarify = next(r for r in bad_p3["eval_samples"]["independent_requests"] if r["task_id"] == "I2_POS_CLARIFY_MISSING")
    clarify["feature_dict"]["P3"] = "P3_005"
    v1 = validate_hierarchical_sample(bad_p3)
    assert v1["passed"] is False
    assert any("反向条件校验失败" in e for e in v1["errors"])

    # 2. Tamper baseline to 空 on a reuse task -> must catch empty baseline
    bad_base = copy.deepcopy(valid)
    bad_base["stage4_memory_truth"]["final_by_track"]["TRACK_MAIN"]["有效基线"] = "空"
    v2 = validate_hierarchical_sample(bad_base)
    assert v2["passed"] is False
    assert any("未形成有效基线" in e or "门槛不一致" in e for e in v2["errors"])

    # 3. Tamper multi-business request to have only 1 object -> must catch it
    bad_multi = copy.deepcopy(valid)
    ind = bad_multi["eval_samples"]["independent_requests"][0]
    ind["business_scene"]["业务对象"]["业务对象列表"] = ind["business_scene"]["业务对象"]["业务对象列表"][:1]
    v3 = validate_hierarchical_sample(bad_multi)
    assert v3["passed"] is False
    assert any("缺少第二个业务对象" in e for e in v3["errors"])


def test_zero_history_skips_history_and_matches_cold_start():
    spec = {
        "sample_id": "T_ZERO_HIST_V3",
        "title": "0历史冷启动",
        "scene_goal": "验证0历史跳过历史展开并通过阶段3自动匹配冷启动与域外拒识",
        "seed": 857,
        "profile": {"activity": "medium", "pool": "regular"},
        "capacity": {"events": 10, "days": 30, "requests": 2, "ratio": 0.0},
        "storyline": {"history_scope": "空白"},
        "candidate_request_slots": [
            {"slot_kind": "clarify_unseen", "app1": "tencentmeeting"},
            {"slot_kind": "independent_ood", "app1": "weixin"},
        ],
    }
    s = plan_hierarchical_sample(spec)
    assert s["validation"]["passed"] is True, s["validation"]["errors"]
    assert s["stage2_history_tracks"] == []
    assert s["stage4_history_events"] == []
    assert s["eval_samples"]["memory_state_checks"] == []
    assert "F2_NEG_COLD_START" in s["stage3_matching_selection"]["selected_ids"]
    assert "I3_NEG_OOD_REFUSAL" in s["stage3_matching_selection"]["selected_ids"]


def test_flagship_trace_artifact_passes_backvalidation():
    trace_path = Path("experiments/end_to_end_planning/hierarchical_samples_trace.json")
    assert trace_path.exists()
    data = json.loads(trace_path.read_text(encoding="utf-8"))
    assert data["replay_identical"] is True
    assert data["all_passed"] is True
    assert validate_hierarchical_sample(data["sample"])["passed"] is True
