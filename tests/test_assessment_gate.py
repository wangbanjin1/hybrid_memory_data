"""The gate must fail closed even when pytest itself reports a clean subset."""
from types import SimpleNamespace

import pytest

from scripts.assessment_gate import Results, STEPS, evaluate


@pytest.mark.parametrize("fault", [
    "正常", "漏收", "漏跑", "未登记", "重复", "改参", "跳过", "预期失败",
    "断言失败", "清理失败", "无标准", "无阶段",
])
def test_gate_contract(fault):
    run = Results()
    key = "示例用例"
    case = dict(阶段=STEPS[0], 检查项="输入", 条件="空", 通过标准="拒绝", 定位=key, 输入摘要="原值")
    cases = [case]
    run.items[key] = "原值"
    reports = run.reports[key] = [
        SimpleNamespace(when=phase, passed=True, skipped=False, duration=.01, longrepr=None)
        for phase in ("setup", "call", "teardown")
    ]
    if fault == "漏收":
        run.items.clear()
    elif fault == "漏跑":
        reports.clear()
    elif fault == "未登记":
        cases.clear()
    elif fault == "重复":
        cases.append(case.copy())
    elif fault == "改参":
        run.items[key] = "新值"
    elif fault == "跳过":
        reports[1].passed = False
        reports[1].skipped = True
    elif fault == "预期失败":
        reports[1].wasxfail = "已知问题"
    elif fault in ("断言失败", "清理失败"):
        phase = reports[1 if fault == "断言失败" else 2]
        phase.passed = False
        phase.longrepr = fault
    elif fault == "无标准":
        case["通过标准"] = " "
    elif fault == "无阶段":
        case["阶段"] = "不存在"
    rows = evaluate(cases, run)
    assert rows
    assert all(r["结果"] == "通过" for r in rows) == (fault == "正常")
    assert all(bool(r["原因"]) == (r["结果"] == "阻断") for r in rows)
    if fault in ("断言失败", "清理失败"):
        assert fault in rows[0]["原因"]
