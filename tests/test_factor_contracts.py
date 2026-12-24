"""Independent contracts for model inputs, structural references and coverage accounting."""
import importlib
import json
import sqlite3
from collections import Counter
from copy import deepcopy
from itertools import combinations, product
from pathlib import Path

import pytest

from experiments.end_to_end_planning.review_grid import audit
from experiments.end_to_end_planning.verify_hierarchical import combinations as grid
from src.assessment_plan.factors import METRICS, RULES, TASKS
from src.assessment_plan.hierarchical_batch import review
from src.assessment_plan.planner import credited, thresholds
from src.assessment_plan.scene_routes import domains

ROOT = Path(__file__).resolve().parents[1]
TREE = json.loads((ROOT / "因子树/因子树.json").read_text(encoding="utf-8-sig"))
ROUTER = importlib.import_module("因子组合实验.routing")
ELEMENTS = {
    "故事线": "时间轴 初始状态 历史事件与证据 事件关系 状态演进",
    "场景任务": "业务与应用 时间 任务/工具参数 业务约束",
    "交互过程": "交互轮数 单轮交互行为",
    "意图表达": "话语铺垫 诉求主干 信息呈现 句式修饰 节奏噪声",
}
ROOTS = {d["名称"]: d for d in TREE["维度"]}
TERMINALS = {"叶子", "取值"}


def walk(node):
    yield node
    for child in node["子项"]:
        yield from walk(child)


NODES = [n for d in TREE["维度"] for n in walk(d)]
INDEX = {n["路径"]: n for n in NODES}


def cases(rows):
    return pytest.mark.parametrize("case", [
        pytest.param(row, id=str(i)) for i, row in enumerate(rows, 1)
    ])


@cases(ELEMENTS)
def test_elements(case):
    assert list(ROOTS) == list(ELEMENTS) and len(TREE["维度"]) == 4
    assert [n["名称"] for n in ROOTS[case]["子项"]] == ELEMENTS[case].split()


@cases(["意图生成体验保障", "算网助端(toC)", "端网意图节能", "网内意图"])
def test_domain_status(case):
    assert len(domains()) == 4
    assert domains()[case] == (case == "意图生成体验保障")
    node = INDEX["场景任务 / 业务与应用 / " + case]
    if domains()[case]:
        assert {n["名称"] for n in node["子项"]} == {"业务类型", "目标应用", "子业务类型", "场景上下文"}
    else:
        assert node["状态"] == "预留扩展" and not node["子项"]


@cases(["开直播", "视频", "短视频", "云游戏", "会议", "游戏", "语音通话", "视频通话", "网页浏览", "大文件传输"])
def test_service_metrics(case):
    row, = [x for x in TREE["业务目录"] if x["业务类型"] == case]
    required, optional = [
        {"初始缓冲时长" if x == "初始缓冲" else x for x in row[k].split("、")}
        for k in ("必填指标", "可选指标")
    ]
    assert required and not required & optional and required | optional <= METRICS.keys()
    assert (required, optional) == (
        set(ROUTER.required_kqi_cn(case)), set(ROUTER.optional_kqi_cn(case))
    ), f"{case}必填与可选分类不一致，目录必填{sorted(required)}，路由必填{ROUTER.required_kqi_cn(case)}"


@cases(list(RULES["app_catalog"]))
def test_application(case):
    app = RULES["app_catalog"][case]
    assert app["business_id"] in RULES["businesses"]
    uses = app["sub_services"]
    assert uses and len(uses) == len(set(uses))
    for use in uses:
        assert "场景任务 / 业务与应用 / 意图生成体验保障 / 业务类型 / " + use in INDEX
        assert ROUTER.service[use] in RULES["businesses"] and ROUTER.support(use)


@cases(product(["short", "medium", "long"], [3, 4, 6]))
def test_policy(case):
    activity, cycle = case
    limits = thresholds({"activity": activity, "cycle_min": cycle})
    assert limits["C"] == cycle
    assert limits["H"] == {"short": 4, "medium": 5, "long": 7}[activity]


@cases(list(TASKS))
def test_task_evidence(case):
    assert len(TASKS) == len(TREE["任务审核"]) == 65
    row = TREE["任务审核"][list(TASKS).index(case)]
    assert row["任务"].split("（")[0] == TASKS[case]["title"].split("（")[0]
    assert all(row[k] for k in ("证据", "核对", "交互", "条件", "路径", "结论"))
    missing = sorted(set(row["路径"]) - INDEX.keys())
    assert not missing, "任务审核失效路径 " + "、".join(missing)


def check_node(node, parent):
    name, kind = node["名称"], node["类型"]
    assert name.strip() and node["路径"] == " / ".join([*parent, name]), "父子路径不符"
    assert node["依据"].strip() and node["条件"].strip(), "缺少依据或激活条件"
    children = node["子项"]
    size = len(children)
    assert size == len({c["名称"] for c in children}), "同级重名"
    lo, hi = node["下限"], node["上限"]
    assert type(lo) is type(hi) is int and 0 <= lo <= hi <= size, "数量越界"
    if kind in TERMINALS:
        assert not children, "叶子仍有子项"
    else:
        assert children and hi > 0, "空分支"
        bounds = {"组合": (size, size), "单选": (1, 1), "互斥选择": (1, 1), "可选": (0, 1)}
        assert kind in bounds or kind == "多选", "未知类型"
        if kind in bounds:
            assert (lo, hi) == bounds[kind], "选取规则错误"
    for child in children:
        check_node(child, [*parent, name])


@cases([(d, e) for d, names in ELEMENTS.items() for e in names.split()])
def test_subtree(case):
    d, e = case
    node = INDEX[d + " / " + e]
    check_node(node, [d])
    for n in walk(node):
        i = ROUTER.paths[n["路径"]]
        assert [ROUTER.N(k) for k in ROUTER.chain[i]] == n["路径"].split(" / ")
        assert (i in ROUTER.leaves) == (n["类型"] in TERMINALS)
        if i in ROUTER.leaves:
            assert (i in ROUTER.inactive) == (n.get("状态") in ("预留扩展", "待审核"))


@cases(ELEMENTS)
def test_tree_totals(case):
    assert len(INDEX) == len(NODES) == len(ROUTER.nodes) == 709
    assert len(ROUTER.leaves) == 515
    check_node(ROOTS[case], [])
    items = list(walk(ROOTS[case]))
    assert (len(items), sum(not n["子项"] for n in items)) == {
        "故事线": (247, 174), "场景任务": (210, 148), "交互过程": (75, 54), "意图表达": (177, 139)
    }[case]


@cases(["故事线", "业务场景", "交互过程", "意图表达"])
def test_source_refs(case):
    rows = [r for r in TREE["原表映射"] if r["维度"] == case]
    assert len(TREE["原表映射"]) == 205
    assert len(rows) == {"故事线": 38, "业务场景": 20, "交互过程": 18, "意图表达": 129}[case]
    missing = [f"原行{r['原行']} {r['目标']}" for r in rows if r["目标"] not in INDEX]
    assert not missing, "失效映射 " + "、".join(missing)


@cases(TREE["约束"])
def test_rule_refs(case):
    assert len(TREE["约束"]) == 38
    source = INDEX[case["前项"]]
    assert case["作用于"] in INDEX and case["说明"].strip()
    assert case["操作"] in {"跳过", "校验", "仅此激活", "状态更新", "限定", "派生", "按数量", "互斥"}
    keys = case["命中任一"]
    assert keys and len(set(keys)) == len(keys)
    missing = set(keys) - {c["名称"] for c in source["子项"]}
    assert not missing, "前项无此直接选项，需明确外部取值绑定或改用实际路径 " + "、".join(sorted(missing))


@cases(["父子路径不符", "同级重名", "数量越界", "空分支", "未知类型", "选取规则错误",
        "缺少依据或激活条件", "叶子仍有子项"])
def test_corruption(case):
    node = deepcopy(INDEX["故事线 / 时间轴 / 历史范围"])
    node.update({
        "父子路径不符": {"路径": "错位"},
        "同级重名": {"子项": node["子项"][:1] * 2},
        "数量越界": {"上限": 3},
        "空分支": {"子项": [], "下限": 0, "上限": 0},
        "未知类型": {"类型": "未知"},
        "选取规则错误": {"下限": 0},
        "缺少依据或激活条件": {"条件": " "},
        "叶子仍有子项": {"类型": "叶子"},
    }[case])
    with pytest.raises(AssertionError, match=case):
        check_node(node, ["故事线", "时间轴"])


AXES = {
    "主线周期": ["日", "周", "月", "无固定周期"],
    "自主执行次数": [1, 4, 5],
    "含独立支线": [False, True],
    "期限": ["不适用", "限期", "长期"],
    "来源": ["仅单据", "对话与单据"],
}


@pytest.fixture(scope="module")
def records():
    return [audit(spec) for spec in grid()]


@cases([keys for n in (1, 2, 3, 5) for keys in combinations(AXES, n)])
def test_projection(case, records):
    expected = set(product(*(AXES[k] for k in case)))
    observed = {tuple(row["条件"][k] for k in case) for row in records}
    assert len(records) == 144
    assert observed == expected, f"缺失{expected - observed}，额外{observed - expected}"


@cases(["通过齐额", "通过缺额", "拒绝对照齐额", "拒绝对照缺额", "原目标任务", "审查明细", "证据缺口"])
def test_ledger(case, records):
    assert len({r["编号"] for r in records}) == len(records) == 144
    if case == "审查明细":
        path = ROOT / "experiments/end_to_end_planning/规则审查明细.json"
        saved = json.loads(path.read_text(encoding="utf8"))
        assert saved["明细"] == records
        assert saved["统计"] == {"总数": 144, "原目标通过": 76, "反事实可选题": 68, "状态": {"待盲审": 144}}
    elif case == "原目标任务":
        titles = {t["title"] for t in TASKS.values()}
        hits = {x for r in records if r["原目标通过"] for x in r["对照入选"]}
        assert hits <= titles and len(hits) == 15 and len(titles - hits) == 50
    elif case == "证据缺口":
        reasons = Counter(tuple(r["缺口"]) for r in records if not r["原目标通过"])
        a, b = "仅单据无法证明用户明确修改偏好", "变更前缺少有效偏好基线"
        assert reasons == {(a,): 28, (b,): 20, (a, b): 20}
    else:
        counts = Counter((r["原目标通过"], r["请求缺额"]) for r in records)
        key, count = {"通过齐额": ((True, 0), 70), "通过缺额": ((True, 1), 6),
                      "拒绝对照齐额": ((False, 0), 56), "拒绝对照缺额": ((False, 1), 12)}[case]
        assert counts[key] == count


@cases(["空批次", "单任务", "同任务不同组合", "不同任务同组合", "重复观测", "分批合并"])
def test_credit(case):
    first, second = list(TASKS)[:2]
    a = {"id": first, "combo": "场景甲"}
    b = dict(a, combo="场景乙")
    c = dict(a, id=second)
    decisions = {"空批次": [], "单任务": [a], "同任务不同组合": [a, b],
                 "不同任务同组合": [a, c], "重复观测": [a, a], "分批合并": [a, b, c, c]}[case]
    base = credited({}, decisions[:1])
    before = deepcopy(base)
    total = credited(base, decisions[1:])
    assert before == base
    assert total == credited({}, decisions)
    assert total["tasks"] == Counter(x["id"] for x in decisions)
    assert total["pairs"] == Counter(f"{x['id']}@{x['combo']}" for x in decisions)


@cases(product(["pending", "accepted", "rejected"], ["accepted", "rejected", "pending"]))
def test_review_transition(case):
    source, target = case
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE hierarchical_plans(fingerprint TEXT PRIMARY KEY,state TEXT)")
        db.execute("INSERT INTO hierarchical_plans VALUES ('x',?)", (source,))
        db.commit()
        allowed = source == "pending" and target != "pending"
        if allowed:
            review(db, "x", target)
        else:
            with pytest.raises(ValueError):
                review(db, "x", target)
        assert db.execute("SELECT state FROM hierarchical_plans").fetchone()[0] == (
            target if allowed else source
        )
    finally:
        db.close()

