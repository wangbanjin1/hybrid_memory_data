import copy
import sqlite3
from contextlib import closing

import pytest

from experiments.end_to_end_planning.run_hierarchical_demo import FLAGSHIP_SPEC
from src.assessment_plan.hierarchical_batch import reserve, review
from src.assessment_plan.hierarchical_planner import (
    plan_hierarchical_sample,
    validate_hierarchical_sample,
)


@pytest.fixture
def spec():
    return copy.deepcopy(FLAGSHIP_SPEC)


def run(spec):
    a = plan_hierarchical_sample(spec)
    assert a["validation"]["passed"], a["validation"]["errors"]
    return a


def test_costs_and_counts(spec):
    a = run(spec)
    sel = a["stage3_matching_selection"]
    assert sel["budget_ledger"]["planned_events"] == a["validation"]["actual_history_events"] == 11
    assert a["validation"]["request_counts"] == {"独立": 3, "依赖": 2}
    assert (
        sum(len(d["evidence_nodes"]) for d in sel["decisions"])
        == sel["budget_ledger"]["standalone_events_sum"]
    )
    assert len(set(i for d in sel["decisions"] for i in d["evidence_nodes"])) == 11
    spec["capacity"]["events"] = 10
    bad = plan_hierarchical_sample(spec)
    assert not bad["validation"]["passed"] and not bad["stage4_history_events"]


def test_no_requests_still_checks_history(spec):
    spec["candidate_request_slots"] = []
    spec["capacity"]["requests"] = 0
    a = run(spec)
    assert a["validation"]["memory_state_checks"] == 7
    assert not a["validation"]["request_counts"]


def test_natural_month_end(spec):
    spec["storyline"].update(
        period="月", main_repeats=4, reference_date="2024-05-31", span_days=125
    )
    spec["capacity"]["days"] = 125
    a = run(spec)
    assert a["validation"]["periodic_cadence_gaps"]["主线"] == [29, 31, 30]
    assert "M1_PERIODIC" in a["stage3_matching_selection"]["selected_ids"]
    assert "M1_POS_FREQ_HABIT" not in a["stage3_matching_selection"]["selected_ids"]


def test_experience_only_uses_observed_feedback(spec):
    spec["capacity"].update(requests=1, ratio=1, events=11)
    spec["candidate_request_slots"] = [dict(slot_kind="reuse_prewarm", role="支线")]
    a = run(spec)
    assert a["validation"]["shortage"]["依赖"] == 1
    assert not a["eval_samples"]["cross_session_requests"]
    spec["tracks"].update(side_venue="原大型场馆", live_feedback="提前30分钟预热有效")
    b = run(spec)
    assert b["validation"]["actual_history_events"] == 11
    assert b["stage4_memory_truth"]["initial_state"] == {}
    assert b["stage4_memory_truth"]["final_by_track"]["TRACK_SIDE"]["处理经验"]["证据节点"] > 0
    assert b["eval_samples"]["cross_session_requests"][0]["expected_prewarm_minutes"] == 30
    spec["candidate_request_slots"] = [dict(slot_kind="shift_last")]
    c = run(spec)
    assert c["validation"]["actual_history_events"] == 11
    assert c["eval_samples"]["cross_session_requests"][0]["expected_window"] == ["08:30", "09:30"]


def test_replay_tampering(spec):
    a = run(spec)
    for change in (
        lambda x: x["stage4_history_events"].pop(0),
        lambda x: x["stage4_memory_truth"]["transitions"][0]["snapshot"]["TRACK_MAIN"].clear(),
        lambda x: x["eval_samples"]["memory_state_checks"].pop(),
        lambda x: x["eval_samples"]["independent_requests"][0]["interaction"]["轮次明细"][0][
            "五槽位表达"
        ].clear(),
        lambda x: x["eval_samples"]["cross_session_requests"][0]["expected_retrieval"].append(
            "伪记录"
        ),
        lambda x: x["stage3_matching_selection"]["decisions"][-1]["evidence_nodes"].clear(),
    ):
        b = copy.deepcopy(a)
        change(b)
        assert not validate_hierarchical_sample(b)["passed"]


def test_incremental_review(tmp_path, spec):
    path = tmp_path / "ledger.db"
    with closing(sqlite3.connect(path)) as db:
        key = reserve(db, [spec], 1)["reserved"][0]
        review(db, key, "accepted")
    with closing(sqlite3.connect(path)) as db:
        result = reserve(db, [dict(spec, sample_id="another")], 1)
        assert result["shortage"] == 1 and result["skipped"][0][1] == "重复组合"
        spec["candidate_request_slots"] = [dict(slot_kind="shift_last")]
        key = reserve(db, [spec], 1)["reserved"][0]
        review(db, key, "rejected")
        assert reserve(db, [spec], 1)["shortage"] == 1


def test_scene_constraints(spec):
    spec["tracks"]["side_app"] = spec["tracks"]["main_app"]
    assert not plan_hierarchical_sample(spec)["validation"]["passed"]
    spec["storyline"]["history_scope"] = "空白"
    assert not plan_hierarchical_sample(spec)["validation"]["passed"]


def test_start_is_not_a_feature_and_cannot_leak(spec):
    sample = run(spec)
    assert sample["stage4_memory_truth"]["initial_state"] == {}
    assert "prerequisites" not in sample["stage3_matching_selection"]["relations"]
    for slot in sample["stage2_candidate_slots"]:
        assert not {"初始偏好", "初始个人约定", "初始处理经验", "初始业务状态"}.intersection(
            slot["feature_dict"]
        )
    sample["stage4_memory_truth"]["initial_state"] = {"旧偏好": "720P"}
    assert not validate_hierarchical_sample(sample)["passed"]


def test_venue_reference_needs_matching_evidence(spec):
    spec["candidate_request_slots"] = [dict(slot_kind="venue_ref")]
    spec["capacity"].update(requests=1, ratio=1)
    sample = run(spec)
    assert sample["eval_samples"]["cross_session_requests"][0]["task_id"] == "F1_POS_VENUE_REF"
    event = next(e for e in sample["stage4_history_events"] if e["track_role"] == "主线")
    event["场所证据"]["单据关联场所"] = "其他地点"
    assert not validate_hierarchical_sample(sample)["passed"]
    spec["storyline"].update(evidence_source="仅单据", change_mode="保持")
    assert not run(spec)["eval_samples"]["cross_session_requests"]
