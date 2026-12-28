from copy import deepcopy

import pytest

from src.pipeline.history_checks import ALIAS, FACT, PERIOD, history_checks, score_history_check
from src.pipeline.rolling_task_coverage import summarize_task_batches


def story():
    time = "2026-01-05 10:00:00"
    end = "2026-01-05 11:00:00"
    upload = "2026-01-05 11:05:00"
    ticket = dict(gpsi="u", app_id="a", sub_service="视频", cell_id="x", start_time=time,
                  end_time=end, uploaded_at=upload, execution_result="成功")
    event = dict(node_id="e", app="a", cell_id="x", occurred_at=time, ended_at=end,
                 uploaded_at=upload, carrier="ticket", run_status="smooth", sub_service="视频")
    case = dict(persona_id="u", case_id="q", task_id="I1_POS_SINGLE_EXACT", session_event_id="d",
                visible_history_ids=["e"], query_timestamp="2026-01-06 12:00:00")
    dynamic = dict(story_id="u", session_cases={"d": "q"},
                   events=[dict(编号="e", 应用="应用", 单据={"单据编号":"1"}, 内容=ticket, 可见时刻=upload)],
                   session_checks=[dict(事件="d", 连续联合=True, 独立只读=True)])
    episode = dict(ep_id="e", app="a", sub_service="视频", cell_id="x", occurred_at=time,
                   executed=True, run_status="smooth")
    return dict(persona_id="u", stage_a_events=[event], stage_b_eval_cases=[case],
                dynamic_stream=dynamic, final_gold_memory_state=dict(episodic_memory=[episode]))


def test_matrix_keeps_primary_and_counts_history_once():
    s = story()
    case = dict(s["stage_b_eval_cases"][0], case_id="q2", session_event_id="d2")
    s["stage_b_eval_cases"].append(case)
    s["dynamic_stream"]["session_cases"]["d2"] = "q2"
    s["dynamic_stream"]["session_checks"].append(dict(事件="d2", 连续联合=True, 独立只读=True))
    result = summarize_task_batches([("batch", "batch", [s])])
    assert result["total_cases"] == 2
    assert result["task_coverage_65"]["covered_tasks"] == 2
    assert len(history_checks(s)) == 1
    assert history_checks(s)[0]["task_id"] == FACT


@pytest.mark.parametrize("bad", ["late", "unseen", "wrong", "duplicate", "no_replay", "planning_only"])
def test_invalid_history_not_credited(bad):
    s = story()
    s["history_check_tasks"] = [FACT]
    if bad == "late":
        s["stage_b_eval_cases"][0]["query_timestamp"] = "2026-01-05 11:04:00"
    if bad == "unseen":
        s["stage_b_eval_cases"][0]["visible_history_ids"] = []
    if bad == "wrong":
        s["dynamic_stream"]["events"][0]["内容"]["gpsi"] = "other"
    if bad == "duplicate":
        s["stage_a_events"] *= 2
    if bad == "no_replay":
        s["dynamic_stream"]["session_checks"] = []
    if bad == "planning_only":
        s["final_gold_memory_state"] = {}
    assert not history_checks(s)


def test_wrong_alias_scope_and_ambiguous_period_are_rejected():
    alias = dict(alias="小站", target_app="a", target_sub_service="视频", scope="书房")
    period = dict(app="a", sub_service="视频", scope="书房", pattern="工作日固定时段", window="11:00-12:00")
    state = dict(semantic_memory=dict(expressions={"小站": deepcopy(alias)},
                                      subtypes=dict(periodic_time_preferences=[deepcopy(period)])))
    a = dict(task_id=ALIAS, expected=alias)
    p = dict(task_id=PERIOD, expected=period)
    assert score_history_check(a, state) and score_history_check(p, state)
    state["semantic_memory"]["expressions"]["小站"]["scope"] = "客厅"
    state["semantic_memory"]["subtypes"]["periodic_time_preferences"] *= 2
    assert not score_history_check(a, state) and not score_history_check(p, state)
