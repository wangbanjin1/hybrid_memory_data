"""逐会话发布与跨线证据门禁，仅读取原始基线，不联网。"""

import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from scripts.branch_trial import RUN, BranchPlan, build
from scripts.publish_dynamic_batch5_to_studio import SRC_JSON, publish_batch5_to_studio
from src.assessment_plan.profile_trial import Line, Plan, objective
from src.pipeline.config import load_config
from src.pipeline.dynamic_engine import (
    DynamicStory,
    _build_canonical_snapshots,
    reference_agent_for,
    run_story,
)
from src.pipeline.dynamic_factor_pipeline import audit_evidence_sufficiency, session_tasks
from src.pipeline.rule_engine import BusinessRuleEngine
from src.web.services.run_service import RunService


@pytest.fixture(scope="module")
def bundle():
    return build()


@pytest.fixture(scope="module")
def published(bundle, tmp_path_factory):
    return publish_batch5_to_studio(
        bundle=bundle, run_id=RUN, runs_dir=tmp_path_factory.mktemp("batch")
    )


def story(bundle, i):
    return DynamicStory.model_validate(deepcopy(bundle[i]["动态样本"]))


def rows(file):
    return [json.loads(x) for x in file.read_text(encoding="utf8").splitlines()]


def test_all_sessions_in_studio(published):
    svc = RunService(SimpleNamespace(repo_root=Path.cwd(), runs_dir=published.parent), MagicMock())
    assert svc.get_run_overview(RUN)["review_counts"]["total"] == 22
    for i, n in enumerate([1, 7, 6, 4, 4], 1):
        detail = svc.get_user_detail(RUN, f"REAL_00{i}")
        stream = detail["dynamic_stream"]
        sessions = [e for e in stream["events"] if "会话" in e["类型"]]
        assert (
            len(detail["cases"]) == len(sessions) == len(set(stream["session_cases"].values())) == n
        )
        assert {s["编号"] for s in sessions} == set(stream["session_cases"])
        assert all(c["连续联合"] and c["独立只读"] for c in stream["session_checks"])
        assert len(stream["session_checks"]) == len(detail["multi_point_snapshots"]) == n


def test_legacy_baseline_keeps_all_17_sessions(tmp_path):
    out = publish_batch5_to_studio(runs_dir=tmp_path)
    assert len(rows(out / "session_inputs.jsonl")) == 17
    assert (
        sum(len(e["动态样本"]["事件"]) for e in json.loads(SRC_JSON.read_text(encoding="utf8")))
        == 55
    )


def test_session_input_has_no_future_or_target(published):
    inputs = rows(published / "session_inputs.jsonl")
    for item in inputs:
        assert item["会话"] not in {x["编号"] for x in item["可见历史"]}
        assert all(x["可见时刻"] <= item["时间"] for x in item["可见历史"])
        assert all(k not in str(item) for k in ("预期记忆变化", "参考动作", "禁用证据", "评测能力"))
    cases = [
        c for g in rows(published / "eval_ground_truth/Eval.jsonl") for c in g["stage_b_eval_cases"]
    ]
    assert len({c["case_id"] for c in cases}) == len(inputs) == 22
    for item, c in zip(inputs, cases, strict=True):
        assert c["session_event_id"] == item["会话"]
        assert c["visible_history_ids"] == [
            item["故事线"] + "_" + e["编号"] for e in item["可见历史"]
        ]
        assert set(c["gold_evidence_node_ids"]) <= set(c["visible_history_ids"])


def test_no_default_task(bundle):
    s = story(bundle, 1)
    for e in s.事件:
        if e.编号 in ("B1", "B2", "E8"):
            assert session_tasks(s, e) == []
        if e.编号 == "B3":
            assert session_tasks(s, e) == ["M2_POS_AFTER_TTL_OR_UPDATE"]


def test_profile_trace_links_actual_seed_and_line_paths(published):
    records = rows(published / "eval_ground_truth/Eval.jsonl")
    for g in records:
        trace = g["profile"]["profile_derivation"]["match_trace"]
        assert trace == g["dynamic_stream"]["persona_summary"]["画像溯源"]
        for line in trace["子线证据"]:
            assert len(line["六维对照"]) == 6
            assert set(line["路径"]) <= set(g["factor_paths"])
    t = records[2]["profile"]["profile_derivation"]["match_trace"]
    assert (t["扫描"], t["主业务召回"], t["全部应用命中"]) == (300, 93, 9)
    assert (t["同时覆盖时段"], t["部分覆盖时段"], t["时延符合数"]) == (0, 6, 1)
    assert t["原表序号"] == 82 and "腾讯会议" in t["原始应用"]
    main, branch = [line["六维对照"] for line in t["子线证据"]]
    assert [main[0]["观测"], branch[0]["观测"]] == ["应用权重 46.15%", "应用权重 7.69%"]
    assert [main[1]["需求"], branch[1]["需求"]] == ["20:00", "10:00"]
    assert [main[4]["需求"], branch[4]["需求"]] == ["1080P", "720P"]
    assert main[4]["观测"] == branch[4]["观测"] == "缺少画质众数"


def test_mismatched_path_blocks_publication(tmp_path, bundle):
    items = deepcopy(bundle)
    trace = items[2]["六维绑定明细"]["画像溯源"]
    trace["子线证据"][0]["路径"].append("故事线 / 时间轴 / 历史范围 / 空白")
    with pytest.raises(ValueError, match="PROFILE_TRACE_PATH_MISMATCH"):
        publish_batch5_to_studio(bundle=items, run_id=RUN, runs_dir=tmp_path)


def test_task_registry_and_scope(published):
    from src.assessment_plan.factors import TASKS
    from src.pipeline.dynamic_factor_pipeline import TASK_METADATA
    assert set(TASK_METADATA) <= TASKS.keys()
    gt = rows(published / "eval_ground_truth/Eval.jsonl")
    for row in gt:
        assert set(row["matched_tasks"]) <= TASKS.keys()
        for case in row["stage_b_eval_cases"]:
            if case["reference_action"]["final_action"] == "撤销":
                assert not case["candidate_tasks"]
    assert "M2_POS_DURING_TTL" in gt[2]["matched_tasks"]
    assert "I3_NEG_OOD_REFUSAL" in gt[4]["matched_tasks"]


@pytest.mark.parametrize(
    "kind,code",
    [
        ("串线", "CROSS_LINE_WITHOUT_BASIS"),
        ("旧值", "STALE_BRANCH_PREFERENCE"),
        ("错日", "CROSS_LINE_DATE_MISMATCH"),
        ("漏引用", "INVALID_LINK_SCOPE"),
        ("晚到", "CITED_INVISIBLE_EVIDENCE"),
        ("自引", "NOT_PRIOR_EVIDENCE"),
        ("无能力", "MISSING_SESSION_ABILITY"),
        ("重复单据", "MISSING_OR_DUPLICATE_TICKET"),
        ("伪造来源", "INSUFFICIENT_HABIT_SUPPORT"),
        ("漏写", "WRITE_PLAN_MISMATCH"),
    ],
)
def test_evidence_counterexamples(bundle, kind, code):
    s = story(bundle, 2 if kind in ("错日", "漏引用") else 1)
    ev = {x.编号: x for x in s.事件}
    act = ev["B3"].参考动作[-1]
    if kind == "串线":
        act.引用证据.append("E5")
    if kind == "旧值":
        act.模板[0].kqi["rtt_ms"] = 40
    if kind == "错日":
        act.模板[0].target_date = "2026-12-26"
    if kind == "漏引用":
        act.引用证据.remove("E12")
    if kind == "晚到":
        ev["B2"].可见时刻 = ev["E14"].发生时刻
    if kind == "自引":
        act.引用证据.append("B3")
    if kind == "无能力":
        ev["B3"].评测能力 = []
    if kind == "重复单据":
        ev["E1"].单据.单据编号 = ev["E2"].单据.单据编号
    if kind == "伪造来源":
        ev["E1"].单据.选择来源 = "系统默认"
    if kind == "漏写":
        ev["B1"].参考动作[-1].记忆写入 = {}
    ok, errors = audit_evidence_sufficiency(s, BusinessRuleEngine(load_config()["business_rules"]))
    assert not ok and any(x.startswith(code) for x in errors), errors


def test_standard_meeting_record(published):
    stream = rows(published / "eval_ground_truth" / "Eval.jsonl")[1]["dynamic_stream"]
    assert "迟到" not in json.dumps(stream, ensure_ascii=False)
    events = {e["编号"]: e for e in stream["events"]}
    ticket = events["E11"]
    assert ticket["类型"] == "网元单据"
    assert ticket["可见时刻"] == ticket["内容"]["uploaded_at"] > ticket["内容"]["end_time"]
    assert ticket["可见时刻"] < events["E12"]["发生时刻"]
    assert not events["E12"]["参考动作"][-1]["引用证据"]
    assert events["E14"]["参考动作"][-1]["引用证据"] == ["E11"]
    summary = next(s for s in stream["session_summary"] if s["event_id"] == "E14")
    assert "情景记忆" in summary["memory_dep"]
    assert any("腾讯会议" in title for title in summary["causal_titles"])


@pytest.mark.parametrize("index,event,field,change,reason", [
    (1, "E13", "子线", "主线", "E13 子线"),
    (4, "E2", "发生时刻", "2026-12-06T20:30:00+08:00", "每周同一时刻"),
    (0, "E1", "参考对话", [], "对话轮次与角色"),
    (3, "E10", "输入形态", "半结构化", "历史会话输入形式"),
    (1, "E14", "引用证据", ["E5"], "记忆类型"),
    (1, "E11", "码率", 3000, "E11 单据字段"),
    (2, "E9", "临时有效期至", "2026-12-24T23:59:00+08:00", "E9 临时有效期至"),
])
def test_reject_factor_drift_before_writing(tmp_path, bundle, index, event, field, change, reason):
    items = deepcopy(bundle)
    record = next(e for e in items[index]["动态样本"]["事件"] if e["编号"] == event)
    if field == "引用证据":
        record["参考动作"][-1][field] = change
    elif field == "码率":
        record["内容"]["params"]["bitrate_kbps"] = change
    else:
        record[field] = change
    with pytest.raises(ValueError, match=reason):
        publish_batch5_to_studio(bundle=items, run_id=RUN, runs_dir=tmp_path)
    assert not (tmp_path / RUN).exists()


def test_published_overview_uses_actual_evidence(published):
    streams = [s["dynamic_stream"] for s in rows(published / "eval_ground_truth/Eval.jsonl")]
    meeting, game = streams[1]["story_overview"]
    assert meeting["门槛"] == meeting["形成次数"] == 5
    assert meeting["依据"] == ["E1", "E2", "E3", "E4", "E5"]
    assert game["门槛"] is None and not game["依据"]
    weekly = streams[4]["story_overview"][0]
    assert weekly["规律"] == "每周日 21:00" and weekly["形成次数"] == 4
    assert all("因子规划" not in str(stream) for stream in streams)


def test_late_receipt_cannot_write_early(bundle):
    s = story(bundle, 1)
    events = {e.编号: e for e in s.事件}
    events["E5"].可见时刻 = events["E12"].发生时刻
    snaps = _build_canonical_snapshots(s)
    assert "腾讯会议:画质" not in snaps["E8"].记忆状态
    assert snaps["E12"].记忆状态["腾讯会议:画质"] == 720
    res = run_story(s, reference_agent_for(s))
    actual = {r["事件"]: r["终态记忆"] for r in res["事件结果"]}
    assert "腾讯会议:画质" not in actual["E8"] and actual["E12"]["腾讯会议:画质"] == 720


def test_bad_input_not_published(tmp_path, bundle):
    items = deepcopy(bundle)
    items[2]["动态样本"]["事件"][-1]["参考动作"][-1]["引用证据"] = ["E8"]
    with pytest.raises(ValueError):
        publish_batch5_to_studio(bundle=items, run_id=RUN, runs_dir=tmp_path)
    assert not (tmp_path / RUN).exists()


@pytest.mark.parametrize("role", ["相互独立", "相互支持", "资源竞争"])
def test_line_role_routing(role):
    p = Plan(
        "支线关系",
        (Line("tencentmeeting", "会议", 10, 4), Line("youku_vod", "视频", 20, 2, relation=role)),
    )
    assert any(path.endswith("支线作用 / " + role) for path in objective(p)["子线"][1]["子线路径"])
    if role == "资源竞争":
        with pytest.raises(ValueError):
            BranchPlan(role, 40, 40).apply(p)
