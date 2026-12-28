"""核对历史证据与现树的路径差异，按任务独立检查数值门槛。"""

import json
from pathlib import Path

from scripts import factor_justification as old
from scripts.full_tree_review import INDEX, LEAVES, check_rules
from src.assessment_plan.evidence_paths import REP, canonical
from src.assessment_plan.factors import TASKS
from src.assessment_plan.planner import thresholds

OUT = Path("动态评测样本重构/因子版本与任务差分.json")


def migrate(paths, current):
    """一个旧叶可同时陈述生命周期和重复次数，保留联合条件。"""
    mapping = {p: canonical([p]) for p in paths}
    reached = {q for targets in mapping.values() for q in targets}
    if reached != set(current):
        raise ValueError(
            f"路径不完整，旧值悬空 {reached - set(current)}，新值无来源 {set(current) - reached}"
        )
    return {p: targets for p, targets in mapping.items() if targets != [p]}


def frequency_checks(task, activity):
    rule = task["conditions"]["有效重复次数"]
    limits = thresholds({"activity": activity})
    if rule not in (">=H", ">=C", "weak"):
        raise ValueError("未定义次数规则")
    limit = limits["C" if rule == ">=C" else "H"]
    low, high = limits["weak"]
    # 稳定高频是开放区间，检查其首个整数，不将代表点当作取值上限。
    buckets = {
        "零次": [0],
        "偶发未达门槛": list(range(1, limit)),
        "刚达门槛": [limit],
        "稳定高频": [limit + 1],
    }
    if set(buckets) != {x["名称"] for x in INDEX[REP]["子项"]}:
        raise ValueError("次数档位发生变化")
    tests = []
    for label, counts in buckets.items():
        for count in counts:
            expected = low <= count <= high if rule == "weak" else count >= limit
            passed = old.probe(task, activity, 有效重复次数=count)
            if passed != expected:
                raise ValueError((task["title"], activity, count, expected, passed))
            tests.append(dict(次数=count, 档位=label, 条件匹配=passed))
    return tests


def audit():
    errors = list(check_rules())
    if errors:
        raise ValueError(errors)
    changed = migrate(old.LEAVES, LEAVES)
    baseline, prior = old.contrasts()
    if prior != old.read(old.DEST / "结果.json")["任务差分"] or baseline != len(old.TASKS):
        raise ValueError("旧版任务差分复现失败")
    if TASKS.keys() != old.TASKS.keys():
        raise ValueError("任务清单变化")
    for task in TASKS.values():
        missing = set(task["检查路径"]) - INDEX.keys()
        if missing:
            raise ValueError(missing)
    count, now = old.contrasts(TASKS, INDEX)
    if count != len(TASKS) or not set(now) <= set(LEAVES):
        raise ValueError("当前条件基线或差分路径不一致")
    checks = []
    for task in TASKS.values():
        if "有效重复次数" in task["conditions"]:
            for activity, title in [("short", "低活跃"), ("medium", "中活跃"), ("long", "高活跃")]:
                cases = frequency_checks(task, activity)
                checks.append(dict(任务=task["title"], 活跃度=title, 逐次核查=cases))
    return dict(
        旧版末端=len(old.LEAVES),
        现版末端=len(LEAVES),
        原路径保留=len(old.LEAVES) - len(changed),
        路径拆分=changed,
        通过条件基线=count,
        历史差分路径=len(prior),
        当前枚举差分路径=len(now),
        新增差分路径=sorted(now.keys() - prior.keys()),
        退出差分路径=sorted(prior.keys() - now.keys()),
        当前枚举差分=now,
        次数检查数=sum(len(r["逐次核查"]) for r in checks),
        次数门槛=checks,
    )


if __name__ == "__main__":
    result = audit()
    OUT.parent.mkdir(exist_ok=True, parents=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
