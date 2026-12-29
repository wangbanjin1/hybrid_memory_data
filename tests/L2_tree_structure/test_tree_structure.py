"""Factor tree structure, routing, source references and corruption tests."""

from __future__ import annotations

import importlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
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
    assert len(INDEX) == len(NODES) == len(ROUTER.nodes) == 921
    assert len(ROUTER.leaves) == 622
    check_node(ROOTS[case], [])
    items = list(walk(ROOTS[case]))
    assert (len(items), sum(not n["子项"] for n in items)) == {
        "故事线": (343, 219), "场景任务": (213, 149), "交互过程": (75, 54), "意图表达": (290, 200)
    }[case]


SOURCE_DIM_ROOT = {
    "故事线": "故事线",
    "场景任务": "场景任务",
    "交互过程": "交互过程",
    "意图表达": "意图表达",
}


def validate_source_ref_row(row: dict) -> None:
    targets = row["目标"] if isinstance(row["目标"], list) else [row["目标"]]
    assert targets, f"空映射 原行{row['原行']}"
    expected_root = SOURCE_DIM_ROOT[row["维度"]]
    for target in targets:
        assert target in INDEX, f"失效映射 原行{row['原行']} {target}"
        assert target.startswith(expected_root + " / "), (
            f"合法路径错绑（跨维度）：原表维度={row['维度']} 要求根维度={expected_root}，实际目标={target}"
        )


@cases(["故事线", "场景任务", "交互过程", "意图表达"])
def test_source_refs(case):
    rows = [r for r in TREE["原表映射"] if r["维度"] == case]
    assert len(TREE["原表映射"]) == 205
    assert len(rows) == {"故事线": 38, "场景任务": 20, "交互过程": 18, "意图表达": 129}[case]
    for r in rows:
        validate_source_ref_row(r)


def test_source_ref_valid_path_misbinding_negative():
    """合法路径错绑反例：将意图表达原表映射错绑到合法的故事线路径，必须被跨维度绑定校验拦截。"""
    row = dict(next(r for r in TREE["原表映射"] if r["维度"] == "意图表达"))
    valid_other_dim_path = "故事线 / 时间轴 / 历史范围"
    assert valid_other_dim_path in INDEX
    row["目标"] = valid_other_dim_path
    with pytest.raises(AssertionError, match="合法路径错绑"):
        validate_source_ref_row(row)


@pytest.mark.parametrize("case", TREE["约束"], ids=lambda r: str(r["编号"]))
def test_rule_refs(case):
    assert len(TREE["约束"]) == 32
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

def test_dependency_topology():
    def children(node):
        return {item["名称"]: item for item in node["子项"]}

    def branch(name):
        return children(INDEX[ROUTER.nodes[ROUTER.by[name]]["路径"]])

    assert len(TREE["任务审核"]) == len(ROUTER.tasks) == 65
    for task in TREE["任务审核"]:
        paths = ROUTER.tasks[task["任务标识"]]["检查路径"]
        assert paths == task["路径"]
        assert paths and set(paths) <= INDEX.keys()
    assert set(branch("时间轴")) == {"历史范围"}
    assert not children(branch("历史范围")["空白"])
    assert set(branch("已有")) == {"背景事件分布", "历史回溯距离", "目标时段覆盖"}
    assert set(branch("网络限制")) == {"网络状态未知", "网络状态已核实"}
    assert not branch("网络状态未知")
    assert set(branch("网络状态已核实")) == {"是否资源不足", "是否覆盖不稳"}
    for status, node in branch("事件执行状态").items():
        fields = children(node)
        assert ("历史异常" in fields) == (status == "曾经生效")
        assert ("处理反馈" in fields) == (status != "仅咨询")
        if "处理反馈" in fields:
            feedback = children(fields["处理反馈"])
            assert not children(feedback["无反馈"])
            attribution = children(feedback["有反馈"])
            assert not children(attribution["无法归因到该方法"])
            assert set(children(attribution["可归因到该方法"])) == {"是否明确有效"}
    for source, node in branch("事件证据来源").items():
        fields = children(node)
        assert ("历史输入形态" in fields) == (source != "仅单据")
        assert set(children(fields["场所识别线索"])) == {
            "仅单据": {"无", "仅基站"},
            "仅对话": {"无", "仅场所名"},
            "对话与单据": {"无", "仅基站", "仅场所名", "两者都有"},
        }[source]
    for count, node in branch("有效重复次数").items():
        assert ("重复关系" in children(node)) == (count != "零次")
    assert "场景任务关联" in branch("存在支线")
    for track, node in branch("变化轨迹").items():
        terms = children(children(node)["变更期限"])
        if track in {"逐步迁移", "逐渐弃用"}:
            assert set(terms) == {"长期"}
        else:
            assert set(terms) == {"长期", "仅本次", "限期"}
            assert "观察窗口" in children(terms["限期"])
    assert set(branch("需要记忆")) == {"记忆需求数量"}
    single = {"仅情景记忆", "仅语义记忆", "仅程序记忆"}
    double = single | {"情景与语义", "情景与程序", "语义与程序"}
    for count, node in branch("记忆需求数量").items():
        types = children(children(node)["记忆类型组合"])
        assert set(types) == {
            "单条记忆（1条）": single,
            "双条记忆（2条）": double,
            "多条记忆（≥3条）": double | {"三类记忆协同"},
        }[count]
        for name, item in types.items():
            ratio = count == "多条记忆（≥3条）" and name not in single
            assert set(children(item)) == ({"召回配比要求"} if ratio else set())


def test_expression_slot_logic_routes():
    from random import Random

    prefix = "意图表达 / 信息呈现 / 槽位逻辑关系"
    groups = INDEX[prefix]["子项"]
    assert {g["名称"]: len(g["子项"]) for g in groups} == {
        "取值极性": 3, "取值选择关系": 5, "取值变更关系": 5, "条件依赖关系": 4,
        "槽位关联关系": 5, "约束作用范围": 5, "约束一致性": 5,
    }
    rng = Random(409)
    parent = ROUTER.paths[prefix]
    assert INDEX[prefix]["下限"] == 0
    for group in groups:
        for item in group["子项"]:
            leaf = ROUTER.paths[item["路径"]]
            assert item["示例"] and leaf in ROUTER.route(parent, rng, {leaf})
    choices = {ROUTER.paths[prefix + " / " + key] for key in (
        "取值极性 / 明确否定", "取值极性 / 肯定指定", "取值变更关系 / 新值替换旧值"
    )}
    assert choices <= ROUTER.route(parent, rng, choices)


def test_execution_preconditions():
    from random import Random

    key = "意图表达 / 诉求主干 / 是否附带执行前提条件"
    options = INDEX[key + " / 是 / 前提条件类型"]["子项"]
    assert {c["名称"] for c in options} == {
        "时间条件", "网络状态条件", "终端状态条件", "业务状态条件", "资源可用性条件", "用户确认条件",
    }
    rng = Random(409)
    parent = ROUTER.paths[key]
    no = ROUTER.paths[key + " / 否"]
    assert ROUTER.route(parent, rng, {no}) == {no}
    for item in options:
        leaf = ROUTER.paths[item["路径"]]
        active = ROUTER.route(parent, rng, {leaf})
        assert leaf in active and no not in active
        assert ROUTER.field(active, "是否附带执行前提条件") == "是"
    path = "场景任务 / 任务/工具参数 / 已指定参数 / 参数约束形式"
    assert {c["名称"] for c in INDEX[path]["子项"]} == {
        "精确值", "上限", "下限", "双向区间", "极限值", "近似值", "排除值"
    }
