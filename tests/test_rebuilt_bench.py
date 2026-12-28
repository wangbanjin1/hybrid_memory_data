"""重建样本发布门禁。逐批核对原任务、画像、会话、支线证据及只读输入。"""

import pytest
import os
from pathlib import Path
from scripts.rebuild_bench import ROOT, extract, rows, load


@pytest.fixture(scope="module")
def plans():
    return {p["persona_id"]: p for p in extract()}


@pytest.mark.parametrize(
    "name",
    [
        "batch_01_03_20261228_071344",
        "batch_04_20261228_071347",
        "batch_05_20261228_071349",
        "batch_06_20261228_071350",
        "batch_07_20261228_071353",
    ],
)
def test_rebuilt_batch(name, plans):
    path = Path(os.getenv("USAGE_TEST_RUNS", ROOT / "runs")) / name
    sessions = rows(path / "session_inputs.jsonl")
    byid = {row["题号"]: row for row in sessions}
    assert len(byid) == len(sessions) == load(path / "manifest.json")["total_sessions"]
    seen = set()
    for file in (path / "eval_ground_truth").glob("*.jsonl"):
        for s in rows(file):
            p = plans[s["persona_id"]]
            card = s["sample_factor_card"]
            hist = s["stage_a_events"]
            assert p["card"]["topology"] == card["topology"]
            assert (
                len(hist) == card["stage_a_count"] == sum(card["stage_a_carrier_counts"].values())
            )
            stream = s["dynamic_stream"]
            events = {e["编号"]: e for e in stream["events"]}
            cases = {c["case_id"]: c for c in s["stage_b_eval_cases"]}
            assert len(stream["session_checks"]) == len(cases) == len(stream["session_cases"])
            assert all(x["独立只读"] and x["连续联合"] for x in stream["session_checks"])
            for t in p["tasks"]:
                c = cases[t["task_id"]]
                for field in [
                    "primitive",
                    "polarity",
                    "input_modality",
                    "expected_interaction_mode",
                    "checkpoint_anchor",
                    "requires_memory",
                ]:
                    assert t[field] == c[field], c["case_id"]
            for cid, c in cases.items():
                assert cid not in seen
                seen.add(cid)
                r = byid[cid]
                e = events[r["会话"]]
                assert e["内容"] == r["首轮输入"]
                assert len(e["参考对话"]) == 2 * len(e["参考动作"]) == 2 * e["参考轮次"]
                assert len(e["可按需披露"]) == e["参考轮次"] - 1
                assert not {"参考动作", "参考对话", "禁用证据", "预期记忆变化"} & r.keys()
                assert all(
                    x["类型"] != "当前会话"
                    and x["编号"] != r["会话"]
                    and x["可见时刻"] <= r["时间"]
                    for x in r["可见历史"]
                )
                assert c["expected_gt"]["required_history_node_ids"] == c["gold_evidence_node_ids"]
                assert set(c["gold_evidence_node_ids"]) <= {x["编号"] for x in r["可见历史"]}
                if c["expected_interaction_mode"] == "I3.4":
                    assert "套餐" in e["参考对话"][2]["内容"] and e["参考轮次"] == 3
            names = {x["线路"] for x in stream["story_overview"]}
            assert names == {e["子线"] for e in events.values()}
            assert names <= {"主线", "支线1", "支线2", "域外"}
            for c in cases.values():
                ev = events[c["session_event_id"]]
                assert ev["子线"] == c["subline"]
                assert (ev["子线"] == "域外") == (
                    c["primitive"] == "i3_ood_chitchat_and_midturn_switch"
                    and not c["gold_intent_template"]
                )
            for x in hist:
                assert events[x["node_id"]]["子线"] == x.get("branch", {}).get("line", "主线")
            if not p["has_history"]:
                assert not hist
                continue
            lines = {x["线路"] for x in stream["story_overview"] if x["线路"].startswith("支线")}
            assert len(lines) == int(card["topology"][3])
            for x in hist:
                e = events[x["node_id"]]
                if x["scope"] == "noise":
                    assert e["子线"] == "主线"
                if x["role"] == "hypothetical_consult":
                    assert not e["参考动作"][-1]["记忆写入"]
            for line in lines:
                branch = [x for x in hist if "branch" in x and x["branch"]["line"] == line]
                assert len(branch) in (2, 3)
                e = events[branch[-1]["node_id"]]
                assert e["参考动作"][-1]["引用证据"] == [branch[-2]["node_id"]]
                assert e["参考动作"][-1]["模板"][0]["参数"] == branch[-2]["kpi"]
                if len(branch) == 3:
                    assert e["禁用证据"] == [branch[0]["node_id"]]
                    assert branch[0]["kpi"] != branch[1]["kpi"]
    assert seen == byid.keys()
