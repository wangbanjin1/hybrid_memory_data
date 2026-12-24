"""Run the registered planning checks. Missing or unregistered cases block the gate."""
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "测试门禁"
FILES = ["rule_review", "hierarchical_adapter", "hierarchical_evidence",
         "hierarchical_planner", "static_space", "factor_contracts"]
STEPS = ["因子空间建模", "因子树结构审核", "递归路由与组合", "确定性规则校验",
         "大模型独立语义审查", "审查结果对比", "规则归纳与修正", "覆盖分析与反馈"]


def fingerprint(item):
    params = getattr(getattr(item, "callspec", None), "params", {})
    raw = json.dumps(params, sort_keys=True, default=repr)
    return hashlib.sha256(raw.encode()).hexdigest() if params else ""


class Results:
    def __init__(self):
        self.items = {}
        self.reports = {}
        self.errors = []

    def pytest_collection_finish(self, session):
        for item in session.items:
            if item.nodeid in self.items:
                self.errors.append("重复收集 " + item.nodeid)
            self.items[item.nodeid] = fingerprint(item)

    def pytest_collectreport(self, report):
        if report.failed or report.skipped:
            self.errors.append(str(report.longrepr)[-1600:])

    def pytest_runtest_logreport(self, report):
        self.reports.setdefault(report.nodeid, []).append(report)


def evaluate(catalog, run):
    rows, seen = [], set()
    for case in catalog:
        key = case["定位"]
        reports = run.reports.get(key, [])
        issues = []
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
                issues.append(("跳过" if r.skipped else "预期失败标记" if r.passed else "执行失败")
                              + " " + str(r.longrepr or getattr(r, "wasxfail", ""))[-1600:])
        rows.append(dict(case, 结果="阻断" if issues else "通过", 原因="\n".join(issues),
                         毫秒=round(sum(r.duration for r in reports)*1000, 1)))
    for key in sorted(run.items.keys() - seen):
        rows.append(dict(阶段="未登记", 检查项="待登记", 条件=key, 通过标准="待补充",
                         定位=key, 输入摘要=run.items[key], 结果="阻断", 原因="新增用例未登记", 毫秒=None))
    return rows


def main():
    os.chdir(ROOT)
    target = DIR / "门禁看板.html"
    target.write_text('<meta charset="utf-8">门禁未完成，禁止放行。请检查运行日志。', encoding="utf8")
    catalog = json.loads((DIR / "用例清单.json").read_text(encoding="utf-8-sig"))
    run = Results()
    code = pytest.main(["-q", "--tb=short", *[f"tests/test_{name}.py" for name in FILES]],
                       plugins=[run])
    rows = evaluate(catalog, run)
    success = bool(catalog) and code == 0 and not run.errors and all(r["结果"] == "通过" for r in rows)
    data = dict(阶段=STEPS, 通过=success, 用例=rows, 异常=run.errors, 退出码=int(code),
                完成时间=datetime.now().astimezone().isoformat(timespec="seconds"))
    template = (ROOT / "scripts/assessment_gate.html.tpl").read_text(encoding="utf-8-sig")
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    target.write_text(template.replace("__DATA__", payload), encoding="utf8")
    print("专项门禁", "通过" if success else "阻断", target)
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())


