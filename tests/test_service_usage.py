"""连续会话和单据门禁。按应用、来源会话和实际上传时间核对。"""

from datetime import datetime
from collections import Counter
import os
from pathlib import Path
import pytest
from scripts.rebuild_bench import ROOT, rows, load_config, BusinessRuleEngine
from scripts.service_usage import CONFIG, intent_runs, plan_usage


@pytest.fixture(scope="module")
def stories():
    out = {}
    for path in Path(os.getenv("USAGE_TEST_RUNS", ROOT / "runs")).glob("batch_[0-9]*"):
        sessions = {x["题号"]: x for x in rows(path / "session_inputs.jsonl")}
        for file in (path / "eval_ground_truth").glob("*.jsonl"):
            for s in rows(file):
                out[s["persona_id"]] = (s, sessions)
    batches = Counter(k.split("_")[0] for k in out)
    assert sum(batches[f"N{i:02d}"] for i in range(1, 8)) == 112
    if not os.getenv("USAGE_TEST_RUNS") or any(k >= "N08" for k in batches):
        assert [batches[f"N{i:02d}"] for i in range(8, 11)] == [20, 20, 20]
    return out


def test_each_application_runs_separately(stories):
    multiple = Counter()
    for s, _ in stories.values():
        receipts = {e["node_id"]: e for e in s["usage_tickets"]}
        seen = set()
        for ev in s["dynamic_stream"]["events"]:
            if ev.get("执行方式") not in ("连续会话","历史回放"):
                continue
            intents = ev["参考动作"][-1]["模板"]
            count = 0
            for i, (result, t) in enumerate(zip(ev["运行情况"], intents, strict=True), 1):
                if result["状态"] in ("未采纳", "采纳后未使用"):
                    assert "单据" not in result
                    continue
                e = receipts[result["单据"]]
                assert e["source_event"] == ev["编号"] and e["intent_index"] == i
                assert e["app"] == t["app"] and e["sub_service"] == t["用途"]
                assert ev["发生时刻"] <= e["timestamp"] < e["ended_at"] < e["uploaded_at"]
                assert e["node_id"] not in seen
                seen.add(e["node_id"])
                count += 1
            if len(intents) > 1:
                multiple[count] += 1
        assert seen == receipts.keys()
    assert sum(multiple.values()) == (11 if len(stories) == 112 else 13)
    assert set(multiple) == {0, 1, 2}


def test_normal_upload_delay():
    for path in Path(os.getenv("USAGE_TEST_RUNS", ROOT / "runs")).glob("batch_*/eval_ground_truth/*.jsonl"):
        for s in rows(path):
            for e in s["dynamic_stream"]["events"]:
                if not e.get("单据"):
                    continue
                t = e["内容"]
                assert e["可见时刻"] == t["uploaded_at"]
                delay = (
                    datetime.fromisoformat(t["uploaded_at"]) - datetime.fromisoformat(t["end_time"])
                ).total_seconds()
                assert 60 <= delay <= 1200


def test_visibility_and_snapshot_isolation(stories):
    for s, sessions in stories.values():
        stream = s["dynamic_stream"]
        timeline = {
            e["编号"]: e
            for e in stream["events"]
            if e.get("来源会话") or e.get("执行方式") == "连续会话"
        }
        for e in stream["events"]:
            if e["类型"] != "当前会话":
                continue
            r = sessions[stream["session_cases"][e["编号"]]]
            expected = (
                {k for k, v in timeline.items() if v["可见时刻"] < e["发生时刻"]}
                if e["执行方式"] != "阶段快照"
                else set()
            )
            assert {x["编号"] for x in r["可见历史"]} & timeline.keys() == expected
            assert all(x["可见时刻"] <= r["时间"] for x in r["可见历史"])


def test_first_use_consult_then_request(stories):
    s, _ = stories["N07_R063"]
    assert s["profile"]["activity_tier"]
    assert s["dynamic_stream"]["service_usage"]["阶段"] == "首次使用"
    first, receipt, consult, second, last = s["dynamic_stream"]["events"]
    assert [x["此前记录数"] for x in (first, consult, second)] == [0, 2, 3]
    assert consult["运行情况"] == []
    assert receipt["内容"]["app_id"] == "youku_vod"
    assert last["内容"]["app_id"] == "bilibili_vod"
    assert "已有的安排" not in second["内容"]


def test_changed_parameter_not_original(stories, monkeypatch):
    s, _ = stories["N07_R063"]
    c = s["stage_b_eval_cases"][-1]
    monkeypatch.setitem(CONFIG["运行指定"], c["case_id"], ["调整后运行"])
    monkeypatch.setitem(c["gold_intent_template"], "actual_kqi", dict(rtt_ms=30))
    rules = BusinessRuleEngine(load_config()["business_rules"])
    ((result, e),) = intent_runs(c, s["profile"], {}, rules)
    assert result["状态"] == "调整后运行"
    assert e["kpi"]["rtt_ms"] == 30 != c["gold_intent_template"]["kqi"]["rtt_ms"]


def test_usage_dimensions_consistent_with_tree(stories):
    from experiments.end_to_end_planning.static_space import catalogue

    story = {x["name"]: x for x in catalogue()[0]["children"]}
    initial = {x["name"]: x for x in story["初始状态"]["children"]}
    assert set(initial) == {"服务使用阶段", "服务使用频率"}
    assert {x["name"] for x in initial["服务使用阶段"]["children"]} == set(CONFIG["使用权重"])
    levels = {x["name"] for x in initial["服务使用频率"]["children"]}
    assert levels == set(CONFIG["使用概率"])
    assert all(0 < p < 1 for p in CONFIG["使用概率"].values())
    for weights in CONFIG["使用权重"].values():
        assert set(weights) == levels and min(weights.values()) > 0
    first = CONFIG["使用权重"]["首次使用"]
    assert first["低频"] > first["中频"] + first["高频"]
    runs = next(x for x in story["历史事件与证据"]["children"] if x["name"] == "方案采纳与运行")
    assert {x["name"] for x in runs["children"]} == {
        "未采纳", "采纳后未使用", "按方案运行", "调整后运行"
    }
    for s, _ in stories.values():
        usage = plan_usage(s)
        assert usage.items() <= s["dynamic_stream"]["service_usage"].items()
        assert plan_usage({**s, "profile": {}}) == usage


def test_returning_user_can_have_empty_window(monkeypatch):
    record = dict(persona_id="窗口外使用过", stage_a_events=[])
    monkeypatch.setitem(CONFIG["阶段指定"], record["persona_id"], "长期使用")
    assert plan_usage(record)["阶段"] == "长期使用"
    monkeypatch.setitem(CONFIG["阶段指定"], record["persona_id"], "首次使用")
    with pytest.raises(ValueError):
        plan_usage({**record, "stage_a_events": [{}]})
