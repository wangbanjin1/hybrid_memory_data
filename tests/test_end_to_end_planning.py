"""Unit tests for task tree, task relations, unified matching, branch-aware selection, and Stage-4 timeline/truth."""

from __future__ import annotations

import json
from pathlib import Path

from src.assessment_plan import planner
from src.assessment_plan.task_registry import (
    BRANCH_META,
    TASK_META,
    TASK_RELATIONS,
    relations_for,
    validate_registry,
)
from src.assessment_plan.unified_matcher import match_features


def test_task_tree_and_relations_valid():
    errors = validate_registry()
    assert errors == []
    assert len(TASK_META) == 65
    assert len(BRANCH_META) == 9
    assert "prerequisites" not in TASK_RELATIONS
    assert len(TASK_RELATIONS["history_reuse"]) >= 11
    assert len(TASK_RELATIONS["paired_controls"]) >= 18
    assert len(TASK_RELATIONS["mutex"]) >= 3


def test_unified_matcher_and_paired_selection():
    f = {
        "历史范围": "已有",
        "事件证据来源": "对话与单据",
        "周期粒度": "按周",
        "偏好变化方式": "明确修改",
        "变更期限": "限期",
        "有效重复次数": 5,
        "配置选择方式": "用户自主选择",
        "初始偏好": "无",
        "重复关系": "同配置",
        "事件执行状态": "已结束",
        "目标应用": "tencentmeeting",
        "子业务类型": "会议",
        "交互模式": "I1.3",
        "P2": "P2_002",
        "P3": "P3_005",
    }
    matched = match_features(f, {"activity": "medium", "pool": "regular"})
    assert "M2_POS_DURING_TTL" in matched["feasible_ids"]
    assert "M2_POS_AFTER_TTL_OR_UPDATE" in matched["feasible_ids"]
    assert matched["hit_branches"]
    assert matched["relations"]["paired_controls"]

    cap = {"events": 20, "days": 90, "requests": 2, "ratio": 0.5}
    story = {k: v for k, v in f.items() if k in planner.HISTORY_KEYS}
    solved = planner.solve(
        matched["feasible"], story, cap, planner.budget(cap), {"tasks": {}, "pairs": {}}, 10000
    )
    selected_ids = {t["id"] for t in solved["selected"]}
    assert {"M2_POS_DURING_TTL", "M2_POS_AFTER_TTL_OR_UPDATE"}.issubset(selected_ids)
    assert solved["events"] <= cap["events"]
    assert solved["days"] <= cap["days"]
    assert solved["reuse_saved_events"] >= 0
    assert solved["branch_coverage_delta"]


def test_history_can_support_update_without_an_upstream_test():
    from src.assessment_plan.hierarchical_planner import plan_hierarchical_sample

    sample = plan_hierarchical_sample(
        {
            "sample_id": "ttl-only",
            "candidate_request_slots": [],
            "storyline": {"main_repeats": 4, "period": "周", "has_side_track": False},
            "profile": {"activity": "medium"},
        }
    )
    assert sample["validation"]["passed"]
    ids = sample["stage3_matching_selection"]["selected_ids"]
    assert "M2_POS_DURING_TTL" in ids and "M1_POS_FREQ_HABIT" not in ids
    assert sample["stage4_memory_truth"]["initial_state"] == {}
    assert any("临时覆盖" in t["action"] for t in sample["stage4_memory_truth"]["transitions"])


def test_determinism_and_trace_artifact():
    from experiments.end_to_end_planning.run_hierarchical_demo import FLAGSHIP_SPEC
    from src.assessment_plan.hierarchical_planner import plan_hierarchical_sample

    trace = json.loads(
        Path("experiments/end_to_end_planning/hierarchical_samples_trace.json").read_text(
            encoding="utf8"
        )
    )
    a = plan_hierarchical_sample(FLAGSHIP_SPEC)
    assert trace["sample"] == a == plan_hierarchical_sample(FLAGSHIP_SPEC)
    assert not relations_for(a["stage3_matching_selection"]["selected_ids"])["mutex"]
