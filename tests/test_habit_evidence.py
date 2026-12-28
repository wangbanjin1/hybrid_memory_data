"""高频习惯证据门禁。独立验证目标、时间、重复、场所与来源隔离。"""

import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.habit_review import replay
from src.pipeline.habit_evidence import HABIT, audit_habit
from src.pipeline.rolling_qc import run_gate1_deterministic


@pytest.fixture
def example():
    for path in sorted(Path("runs/archived").glob("batch_0[4-7]*/eval_ground_truth/Eval.jsonl")):
        with path.open(encoding="utf-8-sig") as stream:
            for line in stream:
                row = json.loads(line)
                for case in row["stage_b_eval_cases"]:
                    if case["task_id"] == HABIT:
                        case["prior_occurrence_count"] = len(case["gold_evidence_node_ids"])
                        event = next(
                            e
                            for e in row["stage_a_events"]
                            if e["node_id"] == case["gold_evidence_node_ids"][0]
                        )
                        row["profile"]["location_mapping_hidden"] = {
                            event["cell_id"]: case["probe_spec"]["explicit_slots"]["venue"]
                        }
                        return row, case, event
    pytest.fail("无高频归档")


def test_archive():
    data = list(replay())
    assert len(data) == 32
    assert all(x["历史次数"] == x["引用节点"] + 1 for x in data)
    assert all(x["目标同组单据"] == x["引用节点"] >= x["高频门槛"] for x in data)
    assert Counter(x["场所核查"] for x in data) == {"缺少映射": 22, "映射一致": 8, "映射冲突": 2}
    assert all(x["任务来源"] == "旧档未记" for x in data)


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("计数", "历史次数不符"),
        ("应用", "目标业务或参数不符"),
        ("参数", "目标业务或参数不符"),
        ("迟到", "未结束或未上传"),
        ("禁用", "非法引用"),
        ("重复", "重复引用"),
        ("场所", "映射冲突"),
        ("重复单据", "单据标识重复或缺失"),
    ],
)
def test_alert(example, kind, expected):
    row, c, e = example
    assert not audit_habit(row, c)["检查提示"]
    if kind == "计数":
        c["prior_occurrence_count"] += 1
    elif kind == "应用":
        e["app"] = "另一应用"
    elif kind == "参数":
        e["kpi"]["rtt_ms"] = 999
    elif kind == "迟到":
        e["uploaded_at"] = "2099-01-01 00:00:00"
    elif kind == "禁用":
        c["forbidden_evidence_node_ids"].append(e["node_id"])
    elif kind == "重复":
        c["gold_evidence_node_ids"].append(e["node_id"])
    elif kind == "场所":
        row["profile"]["location_mapping_hidden"][e["cell_id"]] = "其他场所"
    else:
        other = next(
            x for x in row["stage_a_events"] if x["node_id"] == c["gold_evidence_node_ids"][1]
        )
        e["ticket_payload"]["record_id"] = other["ticket_payload"]["record_id"]
    assert expected in audit_habit(row, c)["检查提示"]
    assert any("HABIT_" in x for x in run_gate1_deterministic([row])["errors"])


def test_unknown_is_not_conflict(example):
    row, c, _ = example
    row["profile"]["location_mapping_hidden"] = {}
    result = audit_habit(row, c)
    assert result["场所核查"] == "缺少映射" and not result["检查提示"]
    assert "待核" in result["自主选择"]


def test_cross_scope_cannot_pool_counts(example):
    row, case, event = example
    row["sample_factor_card"]["frequency_bands"]["high_freq_fastpath"][0] = len(
        case["gold_evidence_node_ids"]
    )
    event["scope"] = "另一范围"
    result = audit_habit(row, case)
    assert result["目标同组单据"] == result["高频门槛"] - 1
    errors = run_gate1_deterministic([row])["errors"]
    assert any("HABIT_BELOW_THRESHOLD" in x for x in errors)
