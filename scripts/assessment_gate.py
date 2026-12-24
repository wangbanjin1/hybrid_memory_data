"""Decoupled L1-L8 assessment gate runner.

Reads declarative test registries from 测试门禁/registry/L*.json and discovers target
test files directly from registered case locations (zero hardcoded test filename list).
Missing, skipped, unregistered, or parameter-drifted cases fail closed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "测试门禁"
REGISTRY_DIR = DIR / "registry"
STEPS = [
    "因子空间建模",
    "因子树结构审核",
    "递归路由与组合",
    "确定性规则校验",
    "大模型独立语义审查",
    "审查结果对比",
    "规则归纳与修正",
    "覆盖分析与反馈",
]
EXPECTED_LAYERS = (
    "L1_factor_definition",
    "L2_tree_structure",
    "L3_combination",
    "L4_business_rules",
    "L5_task_mapping",
    "L6_dynamic_expansion",
    "L7_sample_semantics",
    "L8_coverage_and_mutation",
)


def resolve_target_layers(layers: list[str] | None = None) -> list[str]:
    """Return ordered target layer names filtered by optional prefixes."""
    if not layers:
        return list(EXPECTED_LAYERS)
    prefixes = tuple(layers)
    return [layer for layer in EXPECTED_LAYERS if layer.startswith(prefixes)]


def discover_layer_test_files(
    tests_dir: Path = ROOT / "tests",
    layers: list[str] | None = None,
) -> list[str]:
    """Independently discover test_*.py files across target L1-L8 layer directories."""
    discovered: list[str] = []
    for layer in resolve_target_layers(layers):
        layer_dir = tests_dir / layer
        if not layer_dir.is_dir():
            continue
        for py_file in sorted(layer_dir.glob("test_*.py")):
            discovered.append(f"tests/{layer}/{py_file.name}")
    return sorted(discovered)


def check_registry_consistency(
    registry_dir: Path = REGISTRY_DIR,
    tests_dir: Path = ROOT / "tests",
    layers: list[str] | None = None,
) -> list[str]:
    """Verify all target layers are non-empty and match independently discovered test files."""
    issues: list[str] = []
    target_layers = resolve_target_layers(layers)
    if not target_layers:
        return [f"未匹配到任何目标层级：{layers}"]

    registered_files: set[str] = set()
    for layer in target_layers:
        reg_file = registry_dir / f"{layer}.json"
        if not reg_file.exists():
            issues.append(f"缺少层级登记文件：{layer}.json")
            continue
        rows = json.loads(reg_file.read_text(encoding="utf-8-sig"))
        if not isinstance(rows, list) or not rows:
            issues.append(f"层级登记为空：{layer}")
            continue
        for row in rows:
            loc = str(row.get("定位", ""))
            file_part = loc.split("::", 1)[0] if "::" in loc else ""
            if not file_part.startswith(f"tests/{layer}/"):
                issues.append(f"登记路径与所属层不匹配：{layer} -> {loc}")
            else:
                registered_files.add(file_part)

    discovered_files = set(discover_layer_test_files(tests_dir, layers))
    for extra in sorted(discovered_files - registered_files):
        issues.append(f"独立发现测试文件未纳入登记：{extra}")
    for missing in sorted(registered_files - discovered_files):
        issues.append(f"登记测试文件在磁盘不存在：{missing}")
    return issues


def load_catalog(registry_dir: Path = REGISTRY_DIR, layers: list[str] | None = None) -> list[dict[str, Any]]:
    """Load registered test cases from split L1-L8 registry JSON files."""
    files = sorted(registry_dir.glob("L*.json"))
    if layers:
        prefixes = tuple(layers)
        files = [f for f in files if f.stem.startswith(prefixes)]
    catalog: list[dict[str, Any]] = []
    for f in files:
        rows = json.loads(f.read_text(encoding="utf-8-sig"))
        for r in rows:
            r.setdefault("层级", f.stem)
            catalog.append(r)
    return catalog


def registered_test_files(catalog: list[dict[str, Any]]) -> list[str]:
    """Derive target pytest file list directly from registered case locations."""
    return sorted({case["定位"].split("::", 1)[0] for case in catalog if "::" in case.get("定位", "")})


def fingerprint(item: pytest.Item) -> str:
    params = getattr(getattr(item, "callspec", None), "params", {})
    raw = json.dumps(params, sort_keys=True, default=repr)
    return hashlib.sha256(raw.encode()).hexdigest() if params else ""


class Results:
    def __init__(self) -> None:
        self.items: dict[str, str] = {}
        self.reports: dict[str, list[Any]] = {}
        self.errors: list[str] = []

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        for item in session.items:
            if item.nodeid in self.items:
                self.errors.append("重复收集 " + item.nodeid)
            self.items[item.nodeid] = fingerprint(item)

    def pytest_collectreport(self, report: Any) -> None:
        if report.failed or report.skipped:
            self.errors.append(str(report.longrepr)[-1600:])

    def pytest_runtest_logreport(self, report: Any) -> None:
        self.reports.setdefault(report.nodeid, []).append(report)


def evaluate(catalog: list[dict[str, Any]], run: Results) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for case in catalog:
        key = case["定位"]
        reports = run.reports.get(key, [])
        issues: list[str] = []
        if key in seen:
            issues.append("重复登记")
        seen.add(key)
        if case["阶段"] not in STEPS or not all(case[k].strip() for k in ("检查项", "条件", "通过标准")):
            issues.append("缺少有效的审核说明")
        if key not in run.items:
            issues.append("未收集到登记用例")
        elif case["输入摘要"] != run.items[key]:
            issues.append("参数变更，需核对条件与通过标准")
        if [r.when for r in reports] != ["setup", "call", "teardown"]:
            issues.append("未完整执行")
        for r in reports:
            if not r.passed or hasattr(r, "wasxfail"):
                issues.append(
                    ("跳过" if r.skipped else "预期失败标记" if r.passed else "执行失败")
                    + " "
                    + str(r.longrepr or getattr(r, "wasxfail", ""))[-1600:]
                )
        rows.append(
            dict(
                case,
                结果="阻断" if issues else "通过",
                原因="\n".join(issues),
                毫秒=round(sum(r.duration for r in reports) * 1000, 1),
            )
        )
    for key in sorted(run.items.keys() - seen):
        rows.append(
            dict(
                阶段="未登记",
                层级=key.split("/")[1] if "/" in key else "未知",
                检查项="待登记",
                条件=key,
                通过标准="待补充",
                定位=key,
                输入摘要=run.items[key],
                结果="阻断",
                原因="新增用例未登记",
                毫秒=None,
            )
        )
    return rows


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Run decoupled L1-L8 assessment gate")
    parser.add_argument("--layer", nargs="*", default=None, help="Optional layer prefix filter, e.g. L1 L2")
    args = parser.parse_args(argv)

    os.chdir(ROOT)
    if __package__:
        from .build_assessment_view import build
    else:
        from build_assessment_view import build

    target = DIR / "门禁看板.html"
    target.write_text('<meta charset="utf-8">门禁未完成，禁止放行。请检查运行日志。', encoding="utf8")

    build(optional=True)
    consistency_errors = check_registry_consistency(REGISTRY_DIR, ROOT / "tests", layers=args.layer)
    catalog = load_catalog(REGISTRY_DIR, layers=args.layer)
    discovered_files = discover_layer_test_files(ROOT / "tests", layers=args.layer)
    test_files = sorted(set(registered_test_files(catalog)) | set(discovered_files))
    run = Results()
    run.errors.extend(consistency_errors)
    code = pytest.main(["-q", "--tb=short", *test_files], plugins=[run]) if test_files else 1
    rows = evaluate(catalog, run)
    success = bool(catalog) and code == 0 and not run.errors and all(r["结果"] == "通过" for r in rows)
    data = dict(
        范围="局部检查 " + "、".join(args.layer) if args.layer else "全部登记层级",
        阶段=STEPS,
        通过=success,
        用例=rows,
        异常=run.errors,
        退出码=int(code),
        完成时间=datetime.now().astimezone().isoformat(timespec="seconds"),
    )
    template = (ROOT / "scripts/assessment_gate.html.tpl").read_text(encoding="utf-8-sig")
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    target.write_text(template.replace("__DATA__", payload), encoding="utf8")
    build(optional=True)
    logger.info("专项门禁 %s（%d 项，看板：%s）", "通过" if success else "阻断", len(rows), target)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
