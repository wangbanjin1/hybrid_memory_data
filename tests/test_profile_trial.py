"""分层组合门禁。用例分别验证路由、画像、证据范围以及同源对照。"""

from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from scripts.profile_trial import crosscheck, plans, review, summary
from src.assessment_plan.profile_trial import (
    DIMS,
    NODES,
    bind,
    load,
    match,
    materialize,
    objective,
    route,
    validate,
)

POOL = load("data/raw/user_profiles.json")["users"]
TRIAL = plans()


def story(i, mode="自然语言"):
    plan = TRIAL[i]
    return materialize(plan, bind(plan, match(plan, POOL)), mode)


def test_optional_multi_and_inactive():
    key = "意图表达 / 话语铺垫"
    assert route(key, {key: []}) == []
    key = "故事线 / 初始状态 / 初始个人约定"
    assert len(route(key, {key: ["应用简称", "场所代称"]})) == 2
    with pytest.raises(ValueError):
        route(key, {key: ["应用简称"] * 2})
    key = "故事线 / 时间轴 / 历史范围"
    with pytest.raises(ValueError):
        route("故事线 / 时间轴", {key: "空白", key + " / 已有 / 背景事件分布": "均匀"})


@pytest.mark.parametrize(
    "changes",
    [
        {"app": "unknown"},
        {"service": "游戏"},
        {"resolution": -1},
        {"count": -1},
        {"carrier": "unknown"},
        {"latency": 0},
    ],
)
def test_invalid_binding(changes):
    p = TRIAL[1]
    with pytest.raises(ValueError):
        objective(replace(p, lines=(replace(p.lines[0], **changes),)))


@pytest.mark.parametrize(
    "i,count,mode",
    [
        (0, 94, "原始复用"),
        (4, 94, "派生补充"),
        (5, 72, "派生补充"),
        (7, 0, "全新合成"),
        (8, 0, "全新合成"),
    ],
)
def test_profile_modes(i, count, mode):
    p = TRIAL[i]
    before = deepcopy(POOL)
    r = match(p, POOL)
    assert r["扫描"] == 300 and r["召回"] == count and tuple(r["条件"]) == DIMS
    profile = bind(p, r, {"合成设定": "错误数值"})
    assert profile["方式"] == mode and "错误数值" not in str(profile["情境假设"])
    assert before == POOL
    assert all(set(x) == {"位次", "匹配", "允许选择"} for x in summary(1, r)["候选"])


def test_model_rank_and_reuse():
    p = TRIAL[1]
    r = match(p, POOL)
    r["候选"][1]["复用次数"] += 1
    with pytest.raises(ValueError):
        bind(p, r, {"推荐": 2})
    with pytest.raises(ValueError):
        bind(p, r, {"推荐": 4})
    with pytest.raises(ValueError):
        bind(p, match(p, []), {"推荐": 1})
    with pytest.raises(ValueError):
        bind(TRIAL[4], r)
    with pytest.raises(ValueError):
        review([{"序号": 1}], False, None)


def test_scope_and_independent_count():
    s = story(4, "半结构化表单")
    a, b, c = [p["核查"] for p in s["评测点"]]
    assert [x["独立场次"] for x in (a, b, c)] == [5, 2, 2]
    assert sum(len(e["证据"]) for e in s["事件"]) == 14
    assert a["自主单据达到高频门槛"] and not b["自主单据达到高频门槛"]
    assert not any("视频" in path for path in a["规划路径"])
    assert any("历史输入形态" in path for path in c["规划路径"])
    assert not any("历史输入形态" in path for path in b["规划路径"])
    for x in (a, b, c):
        assert all(not NODES[path]["子项"] for path in x["规划路径"])
    negative = story(6)["评测点"][0]["核查"]
    assert negative["独立场次"] == 6 and negative["自主选择单据场次"] == 0
    assert not negative["自主单据达到高频门槛"]


def test_cold_and_weekly():
    assert not story(0)["事件"]
    s = story(2)
    dates = [datetime.fromisoformat(e["开始"]) for e in s["事件"]]
    assert len(dates) == 4 and all(b - a == timedelta(days=7) for a, b in zip(dates, dates[1:]))
    assert s["客观规划"]["子线"][0]["重复门槛"] == 4
    assert story(1)["客观规划"]["子线"][0]["重复门槛"] == 5


@pytest.mark.parametrize(
    "case", ["串线", "重复", "错绑", "篡改来源", "未来证据", "篡改计数", "孤立事件"]
)
def test_tampering(case):
    s = story(3)
    p = s["评测点"][0]
    e = next(x for x in s["事件"] if x["子线"] == "主线")
    if case == "串线":
        p["引用场次"].append("支线1·场次1")
    if case == "重复":
        s["事件"].append(e)
    if case == "错绑":
        e["任务"]["应用"] = "其他应用"
    if case == "篡改来源":
        e["证据"][1]["选择来源"] = "系统默认"
    if case == "未来证据":
        e["证据"][0]["可见时刻"] = p["请求时刻"]
    if case == "篡改计数":
        p["核查"]["独立场次"] = 10
    if case == "孤立事件":
        s["事件"].append(dict(e, 场次="新增", 子线="其他"))
    with pytest.raises(ValueError):
        validate(s)


def test_orthogonal():
    rows = crosscheck(POOL)
    assert len(rows) == 126
    assert len({(r["用途"], r["场次"], r["载体"], r["形态"], r["轮数"]) for r in rows}) == 126
    assert {r["载体"] for r in rows if not r["场次"]} == {None}


def test_all_terminal_paths():
    from src.assessment_plan.profile_trial import route_audit

    rows = route_audit()
    assert len(rows) == 572
    assert {r["目标路径"] for r in rows} == {k for k, v in NODES.items() if not v["子项"]}
