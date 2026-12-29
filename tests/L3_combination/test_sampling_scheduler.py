"""按原始因子树独立核对配置，回放增量组合。"""

import json
from collections import Counter
from itertools import islice
from pathlib import Path

import pytest

from src.assessment_plan import sampling_scheduler as scheduler

ROOT = Path(__file__).resolve().parents[2]


def test_baseline_inventory():
    tree = json.loads((ROOT / "因子树/因子树.json").read_text("utf-8-sig"))
    expected = {}

    def visit(node):
        if (
            node["条件"] == "固定为空，不参与组合"
            or node.get("角色", "").startswith("派生")
            or node.get("状态") in ("待审核", "预留扩展")
            or "预留扩展" in node["依据"]
        ):
            return False
        active = [x for x in node["子项"] if visit(x)]
        if node["子项"] and not active:
            return False
        if node["类型"] in ("单选", "互斥选择", "多选", "可选"):
            expected[node["路径"]] = node
        return True

    for node in tree["维度"]:
        visit(node)
    rows = scheduler.ROWS
    assert len(rows) == len(expected) == 215
    assert set(expected) == {r["路径"] for r in rows}
    assert Counter(r["类别"] for r in rows) == dict(顶层基准=50, 条件次级基准=49, 平权因子=116)
    assert len(scheduler.LEAVES) == 584
    assert scheduler.rt.paths["故事线 / 状态演进 / 回执到达顺序 / 旧回执迟到"] not in scheduler.LEAVES
    assert len(set(scheduler.TASKS)) == 65
    assert len(set(scheduler.PAIRS)) == len(scheduler.PAIRS)
    for pair in scheduler.PAIRS:
        assert all(scheduler.rt.desc[i] & scheduler.LEAVES for i in pair)
    for r in rows:
        name = r["路径"].split(" / ")[-1]
        if name in ("历史回溯距离", "背景事件分布", "生效方式"):
            assert r["类别"] == "平权因子"
        if name in ("参照方式", "场景任务关联"):
            assert r["类别"] == "条件次级基准"
            assert r["基准值"] == ([] if name == "参照方式" else "独立")
    scheduler.validate_config()


def test_multi_limits():
    assert len(scheduler.MULTI) == 21
    for i in scheduler.MULTI:
        row = scheduler.RULES[i]
        n = scheduler.rt.nodes[i]
        assert row["静态范围"] == [n["下限"], n["上限"]]
        lo, hi = row["调度范围"]
        assert n["下限"] <= lo <= hi <= n["上限"]
        assert hi == (1 if n["名称"] in ("历史异常", "语用方式", "边界表达") else 2)
        opts = list(map(scheduler.rt.N, scheduler.OPTIONS[i]))
        scheduler.check_multi(i, opts[:hi])
        if lo:
            with pytest.raises(ValueError):
                scheduler.check_multi(i, opts[: lo - 1])
        with pytest.raises(ValueError):
            scheduler.check_multi(i, (opts + opts)[: hi + 1])
        if hi < min(n["上限"], len(opts)):
            scheduler.check_multi(i, opts[: hi + 1], special=True)


def test_conditional_k():
    k = scheduler.count_k
    timeline = "场景任务 / 时间 / "
    selection = {
        timeline + "时间段数量": "单时间段",
        timeline + "时间段数量 / 多时间段 / 时间段关系": "重叠",
        timeline + "生效方式": "预约生效",
        "场景任务 / 业务约束 / 合规校验 / 时间合法性": "起止倒置",
    }
    assert k(selection) == 0
    selection[timeline + "时间段数量"] = "多时间段"
    assert k(selection) == 2
    selection[timeline + "时间段数量 / 多时间段 / 时间段关系"] = "连续"
    assert k(selection) == 1
    ref = "意图表达 / 信息呈现 / 参照方式"
    selection[ref] = ["用途", "同日"]
    assert k(selection) == 1
    assert k(selection, ["参照语境"]) == 2
    selection[ref] = ["用途", "同日", "场所"]
    with pytest.raises(ValueError):
        k(selection, ["已有"])
    assert k(selection, ["已有"], special=True) == 2
    branch = {"故事线 / 事件关系 / 主线与支线关系 / 存在支线 / 场景任务关联": "相互依赖"}
    assert k(branch) == 0
    assert k(branch, ["存在支线"]) == 1
    assert k({"意图表达 / 句式修饰": ["语言变体", "复杂表达"]}) == 1


def test_pilot_prefixes():
    report = scheduler.pilot()
    replay = list(islice(scheduler.schedule(report["种子"]), 500))
    assert len({s.fingerprint for s in replay}) == 500
    assert all(s.compliant for s in replay)
    assert scheduler.summarize(iter(replay)) == report["增量调度"]
    assert report["纯随机"] == scheduler.summarize(scheduler.candidates(report["种子"], None))
    for a, b in zip(report["增量调度"], report["纯随机"], strict=True):
        counts = a["变化桶"].values()
        assert sum(counts) == a["预算"] == b["预算"]
        assert max(counts) - min(counts) <= 1
        assert a["多选合规率"] == b["多选合规率"] == 1
        assert a["叶子数"] >= b["叶子数"]
        assert a["两两数"] >= b["两两数"]
        assert a["任务数"] > b["任务数"]
        if a["预算"] <= 50:
            assert a["叶子数"] >= b["叶子数"] + 10
            assert a["两两数"] >= b["两两数"] + 10
