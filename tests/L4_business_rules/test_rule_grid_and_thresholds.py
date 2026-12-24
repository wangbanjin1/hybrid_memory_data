"""L4 Business Rules contracts: 144-grid rule verification, 72 threshold boundaries, and binding tamper detection."""

from __future__ import annotations

from copy import deepcopy

import pytest

from experiments.end_to_end_planning.review_grid import audit
from experiments.end_to_end_planning.verify_hierarchical import combinations
from src.assessment_plan.hierarchical_planner import (
    plan_hierarchical_sample,
    stage1_storyline_skeleton,
    validate_hierarchical_sample,
)
from src.assessment_plan.rule_review import evidence_gaps, facts


@pytest.mark.parametrize("spec", list(combinations()), ids=lambda s: s["sample_id"])
def test_grid(spec):
    original = deepcopy(spec)
    s = spec["storyline"]
    changes = s["change_term"] != "保持"
    low = s["main_repeats"] < (5 if s["period"] == "无固定周期" else 4)
    ticket = s["evidence_source"] == "仅单据"
    record = audit(spec)
    assert spec == original
    assert record["原目标通过"] == (not changes or not (low or ticket))
    assert record["规则"] == record["缺口"]
    assert len(record["规则"]) == (int(low) + int(ticket) if changes else 0)
    assert record["状态"] == "待盲审"
    assert record["对照通过"] and record["对照入选"]
    assert record["请求缺额"] == int(
        ticket and not s["has_side_track"] and (s["period"] == "无固定周期" or s["main_repeats"] == 1)
    )
    assert ("反事实" in record["处理"]) == (not record["原目标通过"])


@pytest.mark.parametrize("activity,h", [("short", 4), ("medium", 5), ("long", 7)])
@pytest.mark.parametrize("period", ["日", "周", "月", "无固定周期"])
@pytest.mark.parametrize("delta", [-1, 0, 1])
@pytest.mark.parametrize("source", ["仅单据", "对话与单据"])
def test_thresholds(activity, h, period, delta, source):
    s = next(combinations())
    s["profile"]["activity"] = activity
    s["capacity"]["days"] = 500
    s["storyline"].update(
        period=period,
        main_repeats=(h if period == "无固定周期" else 4) + delta,
        change_mode="明确修改",
        change_term="长期",
        evidence_source=source,
        span_days=500,
    )
    _, errors = stage1_storyline_skeleton(s, s["profile"], s["capacity"])
    assert errors == evidence_gaps(facts(s))
    assert len(errors) == int(delta < 0) + int(source == "仅单据")


@pytest.mark.parametrize("field", ["任务数", "关系", "任务实例", "涉及场景", "含预留场景", "全部"])
def test_tamper(field):
    spec = next(combinations())
    x = plan_hierarchical_sample(spec)
    scene = next(
        r["business_scene"]
        for r in x["eval_samples"]["independent_requests"]
        if r["business_scene"]["任务规划"]["任务数"] == 2
    )
    assert scene["任务规划"]["关系"]["业务×时间"] == "共享"
    assert scene["任务规划"]["关系"]["业务×参数"] == "独立"
    if field == "全部":
        del scene["任务规划"]
    else:
        scene["任务规划"][field] = None
    assert not validate_hierarchical_sample(x)["passed"]
