"""三方核对的回放、缺失保护与反事实测试。"""

import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from scripts.evidence_review import collect
from src.pipeline.evidence_consistency import RULES, audit_case, catalogue
from src.pipeline.rolling_qc import run_gate1_deterministic


@pytest.fixture(scope="module")
def records():
    data = {}
    for f in sorted(Path("runs/archived").glob("batch_0[4-7]*/eval_ground_truth/Eval.jsonl")):
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            row = json.loads(line)
            for c in row["stage_b_eval_cases"]:
                data.setdefault(c["task_id"], (row, c))
    return data


@pytest.mark.parametrize("key", list(catalogue()), ids=[t["title"] for t in catalogue().values()])
def test_missing_never_certifies(key):
    assert RULES[key]
    out = audit_case({}, {"task_id": key})
    assert out["结论"] == "待核" and out["待核"]


def test_reconciliation():
    summary, details = collect()
    assert set(RULES) == set(catalogue()) and len(summary) == 65
    assert len(details) == 326
    assert Counter(x["请求核对"] for x in details) == {"结构检查通过": 292, "冲突": 32, "待核": 2}
    assert all(x["请求核对"] != "结构检查通过" or not x["待核"] for x in details)
    assert sum(x["常规联合候选"] for x in summary) == 49
    assert sum(bool(x["常规联合候选"]) for x in summary) == 15
    assert sum(x["直接请求"] == 0 for x in summary) == 35
    assert all(x["联合候选"] == "否" for x in details if x["类型"] == "占位")


@pytest.mark.parametrize(
    "key",
    [
        "M1_NEG_CONSULT_REJECT",
        "M1_NEG_NOISE_TICKET_GUARD",
        "I2_NEG_HYPOTHETICAL_CONSULT",
        "I3_NEG_OOD_REFUSAL",
        "I3_NEG_CHITCHAT_CLOSE",
        "F1_NEG_SAME_DAY_AMBIGUOUS",
    ],
)
def test_negative_is_valid(records, key):
    row, case = records[key]
    assert audit_case(row, case)["结论"] == "结构检查通过"


def test_negative_loses_control(records):
    row, c = deepcopy(records["M1_NEG_CONSULT_REJECT"])
    c["forbidden_evidence_node_ids"] = []
    assert "缺可见负例对照" in audit_case(row, c)["待核"]


def test_future_is_blocked(records):
    row, c = deepcopy(records["F1_POS_QUALITY_FILTER"])
    ev = next(x for x in row["stage_a_events"] if x["node_id"] in c["gold_evidence_node_ids"])
    ev["uploaded_at"] = "2099-06-01 10:00:00"
    assert "引用未来证据" in audit_case(row, c)["冲突"]
    assert any("引用未来证据" in e for e in run_gate1_deterministic([row])["errors"])


def test_time_limit_exclusive(records):
    row, c = deepcopy(records["M2_POS_DURING_TTL"])
    assert not audit_case(row, c)["冲突"]
    for e in row["stage_a_events"]:
        if e["node_id"] in c["gold_evidence_node_ids"]:
            e["expires_at"] = c["query_timestamp"]
    assert "引用已到期偏好" in audit_case(row, c)["冲突"]


def test_period_counts_days(records):
    row, c = deepcopy(records["F2_POS_PERIODIC_RESTORE"])
    assert not audit_case(row, c)["待核"]
    for e in row["stage_a_events"]:
        if e["node_id"] in c["gold_evidence_node_ids"]:
            e["occurred_at"] = "2025-05-05 20:00:00"
    assert "周期事实待核" in audit_case(row, c)["待核"]


def test_protected_object(records):
    row, c = deepcopy(records["I1_NEG_PROTECT_UNTOUCHED"])
    t = c["gold_intent_template"]
    t["protected_untouched_apps"] = [t["app"]]
    assert "保护对象被办理" in audit_case(row, c)["冲突"]


def test_no_execution(records):
    row, c = deepcopy(records["I3_NEG_OOD_REFUSAL"])
    c["gold_intent_template"] = {"app": "unexpected"}
    assert "不办理任务生成模板" in audit_case(row, c)["冲突"]


def test_method_boundary(records):
    row, c = deepcopy(records["F3_NEG_EXP_HOLIDAY_POSTPONE"])
    assert "缺对应方法学习记录" in audit_case(row, c)["待核"]
    c["gold_intent_template"]["expected_strategy_applied"] = "EXP_HOLIDAY_POSTPONE_example"
    assert "负例误用原方法" in audit_case(row, c)["冲突"]


def test_independent_time_windows():
    case = dict(
        task_id="I1_POS_INDEPENDENT_MULTI",
        query_timestamp="2026-12-01 08:00:00",
        user_turn1="结构占位",
        reference_action={"category": "fast_path"},
        gold_intent_template={
            "multi_intents": [
                dict(
                    target_date="2026-12-01",
                    app=str(i),
                    venue=str(i),
                    start_time=start,
                    end_time=end,
                )
                for i, (start, end) in enumerate([("09:00", "10:00"), ("10:00", "11:00")])
            ]
        },
    )
    assert audit_case({}, case)["结论"] == "结构检查通过"
    case["gold_intent_template"]["multi_intents"][1]["start_time"] = "09:59"
    assert "意图时间关系不符" in audit_case({}, case)["待核"]


def test_no_misuse_of_control(records):
    row, c = deepcopy(records["M1_NEG_CONSULT_REJECT"])
    c["gold_evidence_node_ids"] = c["forbidden_evidence_node_ids"]
    assert "必需与禁用引用重叠" in audit_case(row, c)["冲突"]
