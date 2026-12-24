"""L3 Factor Combination contracts: scene routing, domain pairs, conditional activation, sharing, and input validation."""

from __future__ import annotations

from itertools import product

import pytest

from src.assessment_plan.scene_routes import ASSURANCE, active_fields, compose, domains


def item(name=ASSURANCE):
    return {"大场景": name, "应用标识": "示例应用", "子业务类型": "示例用途", "时间": {"时段": "上午"}, "参数": {"目标": "流畅"}}


@pytest.mark.parametrize("first,second", list(product(domains(), repeat=2)))
def test_domain_pairs(first, second):
    rows = [item(first), item(second)]
    result = compose(rows, preview=True)
    assert result["关系"]["场景跨度"] == ("同大场景多业务" if first == second else "跨大场景多业务")
    assert result["含预留场景"] == (first != ASSURANCE or second != ASSURANCE)
    if result["含预留场景"]:
        with pytest.raises(ValueError, match="预留"):
            compose(rows)
    else:
        assert compose(rows) == result


@pytest.mark.parametrize("time_mode", ["直接指定", "相对调整"])
@pytest.mark.parametrize("param", ["未指定", "绝对赋值", "增量调整", "相对比例调整", "档位调整"])
@pytest.mark.parametrize("count", [0, 1, 2, 5])
def test_gates(time_mode, param, count):
    if (param == "未指定") != (count == 0):
        with pytest.raises(ValueError):
            active_fields(time_mode, param, count)
        return
    fields = active_fields(time_mode, param, count)
    assert ("时间调整方式" in fields) == (time_mode == "相对调整")
    assert ("参数参考基准" in fields) == (param not in ["绝对赋值", "未指定"])
    assert ("多指标关系" in fields) == (count > 1)


@pytest.mark.parametrize("field", ["参数", "时间"])
def test_share(field):
    a = item()
    b = item()
    c = item()
    assert compose([a])["关系"] == {}
    assert compose([a, b])["关系"]["业务×" + field] == "独立"
    a[field + "组"] = b[field + "组"] = "共享组"
    assert compose([a, b])["关系"]["业务×" + field] == "共享"
    assert compose([a, b, c])["关系"]["业务×" + field] == "部分共享"
    b[field] = {}
    with pytest.raises(ValueError, match="冲突"):
        compose([a, b])


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [item("不存在")],
        [item() | {"应用标识": ""}],
        [item() | {"参数组": ""}],
        [item() | {"时间调整方式": "提前"}],
        [item() | {"参数参考基准": "历史实测值"}],
    ],
)
def test_malformed(bad):
    with pytest.raises(ValueError):
        compose(bad)


def test_relative_time_is_local():
    base = item()
    shifted = dict(base, 时间方式="相对调整", 时间参考基准="上次保障", 时间调整方式="提前")
    tasks = compose([base, shifted])["任务实例"]
    assert tasks[0]["激活字段"] == []
    assert tasks[1]["激活字段"] == ["时间参考基准", "时间调整方式"]
    tasks[1]["时间"].clear()
    assert tasks[0]["时间"] == base["时间"] == {"时段": "上午"}
