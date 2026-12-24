"""The gate must fail closed even when pytest itself reports a clean subset."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.assessment_gate import (
    EXPECTED_LAYERS,
    Results,
    STEPS,
    check_registry_consistency,
    evaluate,
)


def _build_temp_gate_layout(tmp_path: Path) -> tuple[Path, Path]:
    reg_dir = tmp_path / "registry"
    tests_dir = tmp_path / "tests"
    reg_dir.mkdir(parents=True)
    tests_dir.mkdir(parents=True)
    for layer in EXPECTED_LAYERS:
        layer_dir = tests_dir / layer
        layer_dir.mkdir(parents=True)
        test_file = layer_dir / f"test_{layer.lower()}.py"
        test_file.write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        reg_rows = [
            {
                "阶段": STEPS[0],
                "层级": layer,
                "检查项": "占位检查",
                "条件": "基线",
                "通过标准": "通过",
                "定位": f"tests/{layer}/{test_file.name}::test_ok",
                "输入摘要": "",
            }
        ]
        (reg_dir / f"{layer}.json").write_text(json.dumps(reg_rows, ensure_ascii=False), encoding="utf-8")
    return reg_dir, tests_dir


def test_gate_blocks_missing_or_empty_layer(tmp_path: Path):
    """漏层反例：删除 L5 登记文件或清空 L5 登记表必须被门禁一致性检查拦截。"""
    reg_dir, tests_dir = _build_temp_gate_layout(tmp_path)
    assert check_registry_consistency(reg_dir, tests_dir) == []

    # Case 1: Empty L5 registry
    l5_reg = reg_dir / "L5_task_mapping.json"
    l5_reg.write_text("[]", encoding="utf-8")
    empty_issues = check_registry_consistency(reg_dir, tests_dir)
    assert any("层级登记为空：L5_task_mapping" in msg for msg in empty_issues)

    # Case 2: Missing L5 registry file
    l5_reg.unlink()
    missing_l5_issues = check_registry_consistency(reg_dir, tests_dir)
    assert any("缺少层级登记文件：L5_task_mapping.json" in msg for msg in missing_l5_issues)

    # Case 3: Missing L4 registry file (real-world bypass case where removing L4 passed 318 cases)
    reg_dir2, tests_dir2 = _build_temp_gate_layout(tmp_path / "l4_case")
    (reg_dir2 / "L4_business_rules.json").unlink()
    missing_l4_issues = check_registry_consistency(reg_dir2, tests_dir2)
    assert any("缺少层级登记文件：L4_business_rules.json" in msg for msg in missing_l4_issues)
    assert any("独立发现测试文件未纳入登记：tests/L4_business_rules/" in msg for msg in missing_l4_issues)


def test_gate_blocks_unregistered_discovered_file(tmp_path: Path):
    """漏登记反例：磁盘独立发现的新测试文件未在 registry 登记时，门禁必须拦截。"""
    reg_dir, tests_dir = _build_temp_gate_layout(tmp_path)
    extra = tests_dir / "L5_task_mapping" / "test_unregistered_extra.py"
    extra.write_text("def test_hidden():\n    assert True\n", encoding="utf-8")
    issues = check_registry_consistency(reg_dir, tests_dir)
    assert any(
        "独立发现测试文件未纳入登记：tests/L5_task_mapping/test_unregistered_extra.py" in msg
        for msg in issues
    )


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
