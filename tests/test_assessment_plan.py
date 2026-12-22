"""Small feasibility checks, using only metadata and symbolic requirements."""

from pathlib import Path

import openpyxl
import pytest

from src.assessment_plan.factors import CONFIG, DOMAINS, RULES, TASKS, read, span_days
from src.assessment_plan.planner import plan, solve
from src.pipeline.subtype_registry import load_eval_subtypes


def example():
    return read("assessment_plan/example.json")


def job_for(f, holdout=False):
    return dict(
        profile={"pool": "holdout" if holdout else "regular"},
        capacity=dict(events=40, days=400, requests=2, ratio=0.5),
        grids=[{k: [v] for k, v in f.items()}],
    )


def witness(task):
    # Construct a factor-only witness from each rule, without instantiating events.
    f = dict(
        目标应用="tencentmeeting", 子业务类型="会议", 交互模式="I1.1", P2="P2_002", P3="P3_002"
    )
    if task["modes"]:
        f["交互模式"] = task["modes"][0]
    for name, rule in task["conditions"].items():
        if name == "降档例外":
            f["场馆"] = "普通"
        elif name == "复杂表达":
            f["P5"] = "P5_003"
        elif name == "有效重复次数":
            f[name] = 1 if rule == "weak" else 5
        elif name in ("简称对应对象数", "干扰事件数量"):
            f[name] = 1
        else:
            f[name] = rule.split("|")[0]
    if f["交互模式"] == "I1.3" and "P3" not in task["conditions"]:
        f["P3"] = "P3_005"
    if "目标应用" not in task["conditions"]:
        f["目标应用"] = next(
            k for k, v in RULES["app_catalog"].items() if f["子业务类型"] in v["sub_services"]
        )
    elif "子业务类型" not in task["conditions"]:
        f["子业务类型"] = RULES["app_catalog"][f["目标应用"]]["sub_services"][0]
    return f


@pytest.mark.parametrize("code", list(TASKS))
def test_every_mapping_is_reachable(code):
    task = TASKS[code]
    result = plan(job_for(witness(task), code.startswith("E4_")))
    trace = next(iter(result["audit"].values()))
    assert code in trace.get("matched", []), trace.get(
        "invalid", trace.get("unmatched", {}).get(code)
    )
    assert task["check"]
    assert task["cost"] == int(not code.startswith("M"))


def test_registry():
    source = load_eval_subtypes()
    assert len(source) == 60
    for row in source:
        task = TASKS[row["subtype_id"]]
        assert row["primary_tag"] == task["group"]
        if task["cost"]:
            assert task["modes"] == row["allowed_modes"]
    assert CONFIG["observation"]["M3"]["cost"] == 0


def test_workbook_coverage():
    folder = Path(__file__).resolve().parents[1] / "因子表"

    def rows(name, index=0):
        path = next(folder.glob(name + "*.xlsx"))
        book = openpyxl.load_workbook(path, read_only=True)
        try:
            return list(book.worksheets[index].values)[1:]
        finally:
            book.close()

    assert set(CONFIG["story"]) == {r[1] for r in rows("故事线")}
    for name, i in (("业务场景", 1), ("交互过程", 0)):
        assert {r[1] for r in rows(name, i)} <= set(DOMAINS) | {"业务类型"}
    assert set(DOMAINS["交互模式"]) == {r[1] for r in rows("交互过程", 1)}
    assert {r[4] for r in rows("意图表达")} == set().union(*(DOMAINS[f"P{i}"] for i in range(1, 6)))


def test_reuse_and_coverage():
    job = example()
    r = plan(job)
    assert r == plan(job)
    result = r["result"]
    assert result["events"] == 5
    assert result["actual"] == {"节点": 3, "独立": 1, "依赖": 1}
    assert result["days"] == 150
    assert not r["truncated"]
    assert sum(t["added_events"] for t in result["selected"]) == 0
    assert "I1_POS_SINGLE_EXACT" in {t["id"] for t in result["selected"]}
    job["coverage"]["tasks"] = {"I1_POS_SINGLE_EXACT": 8}
    assert "F2_NEG_EXPLICIT_OVERRIDE" in {t["id"] for t in plan(job)["result"]["selected"]}


def test_span_and_capacity():
    job = example()
    job["capacity"]["days"] = 149
    r = plan(job)["result"]
    assert r["shortage"]["依赖"] == 1
    assert any(x["reason"] == "跨度不足" for x in r["rejected"])
    job["capacity"]["events"] = 4
    assert plan(job)["result"] is None
    assert span_days({"周期粒度": "周", "有效重复次数": 3, "周期缺失": "单次缺失"}) == 21


def test_threshold_and_profile():
    job = example()
    job["grids"][0]["有效重复次数"] = [4, 5]
    r = plan(job)
    assert len(r["alternatives"]) == 1
    for key, f in r["combinations"].items():
        if "invalid" not in r["audit"][key]:
            assert ("M1_POS_FREQ_HABIT" in r["audit"][key]["matched"]) == (f["有效重复次数"] == 5)
    job["profile"]["allow"]["目标应用"] = ["ding"]
    assert plan(job)["best"] is None


def test_zero_request_and_ttl():
    f = witness(TASKS["M2_POS_DURING_TTL"])
    f["初始偏好"] = "无"
    job = job_for(f)
    job["capacity"].update(requests=0, events=2)
    r = plan(job)["result"]
    assert r["events"] == 2
    assert r["actual"] == {"节点": 2, "独立": 0, "依赖": 0}
    assert r["initial_events"] == 1
    assert sorted(x["added_events"] for x in r["selected"]) == [0, 1]


def test_exclusion_and_budget():
    # Different history assumptions cannot coexist, even if both would fit.
    r = plan(example())["result"]
    x = next(t for t in r["selected"] if t["track"] == "节点")
    y = dict(x, id="opposite", locks={"历史": "空白"})
    out = solve([x, y], {}, example()["capacity"], {"独立": 1, "依赖": 1}, {}, 100)
    assert len(out["selected"]) == 1
    assert out["rejected"][0]["reason"] == "互斥历史条件"


def test_invalid_and_empty_history():
    job = job_for(witness(TASKS["F2_NEG_COLD_START"]))
    job["capacity"]["events"] = 0
    assert plan(job)["result"]["actual"]["独立"] == 1
    job["grids"][0]["有效重复次数"] = [2]
    assert plan(job)["result"] is None
    job = example()
    job["grids"][0]["子业务类型"] = ["开直播"]
    assert plan(job)["result"] is None
    job = example()
    job["grids"][0]["P2"] = ["P2_038"]
    assert plan(job)["result"] is None


def test_quota_rounding_and_cutoff():
    job = example()
    job["capacity"]["requests"] = 1
    job["search_limit"] = 1
    r = plan(job)
    assert r["truncated"] and r["target"] == {"独立": 0, "依赖": 1}
    job["capacity"]["ratio"] = 1.1
    with pytest.raises(ValueError):
        plan(job)


def test_expiry_budget_is_separate_from_during():
    job = job_for(witness(TASKS["M2_POS_DURING_TTL"]))
    job["capacity"]["days"] = 6
    job["profile"]["min_ttl_days"] = 7
    result = plan(job)["result"]
    assert [t["id"] for t in result["selected"]] == ["M2_POS_DURING_TTL"]
    assert result["rejected"][0]["reason"] == "跨度不足"


def test_coverage_feedback_and_reuse():
    from src.assessment_plan.planner import credited

    job = example()
    job["capacity"].update(requests=1, ratio=1)
    job["grids"][0]["P4"] = ["P4_000", "P4_004"]
    old = plan(job)["result"]
    req = next(x for x in old["selected"] if x["track"] == "依赖")
    job["coverage"] = credited(job["coverage"], [req])
    other = next(x for x in plan(job)["result"]["selected"] if x["track"] == "依赖")
    assert other["combo"] != req["combo"]
    assert other["id"] == req["id"]


def test_revised_experience_rejects_prior_method():
    f = witness(TASKS["F3_POS_EXP_PREWARM_BUFFER"])
    f["处理经验变更"] = "纠正"
    audit = next(iter(plan(job_for(f))["audit"].values()))
    assert "F3_STOP_OLD" in audit["matched"]
    assert "F3_POS_EXP_PREWARM_BUFFER" in audit["unmatched"]


def test_negative_probe_and_positive_conflict():
    job = job_for(witness(TASKS["I3_POS_OVER_CAP_NEGOTIATE"]))
    assert plan(job)["result"]["actual"]["独立"] == 1
    job = example()
    job["grids"][0]["参数类型"] = ["初始缓冲时长"]
    assert plan(job)["result"] is None


def test_voice_and_video_use_different_parameter_contracts():
    job = job_for(
        dict(
            目标应用="weixin_voip",
            子业务类型="语音通话",
            交互模式="I1.1",
            P2="P2_002",
            P3="P3_003",
            参数类型="分辨率",
            业务数量="单业务",
        )
    )
    assert plan(job)["result"] is None
    job["grids"][0]["子业务类型"] = ["视频通话"]
    assert plan(job)["result"]["actual"]["独立"] == 1


def test_shared_history_does_not_duplicate_same_request():
    job = example()
    job["capacity"].update(requests=4, ratio=0.5)
    result = plan(job)["result"]
    assert result["shortage"] == {"独立": 1, "依赖": 1}
    requests = [t["combo"] for t in result["selected"] if t["requests"]]
    assert len(set(requests)) == len(requests) == 2
