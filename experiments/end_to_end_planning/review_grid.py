"""Run from repo root with python -m experiments.end_to_end_planning.review_grid."""
import argparse
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

from .verify_hierarchical import combinations, plan_hierarchical_sample
from src.assessment_plan.rule_review import facts, review
from src.assessment_plan.factors import TASKS


def audit(spec, client=None, model=None, reviewer=None):
    row = facts(spec)
    original = plan_hierarchical_sample(spec)
    val = original["validation"]
    result = review(row, val, client, model, reviewer)
    result.update(编号=spec["sample_id"], 条件=row, 原目标通过=val["passed"])
    alternative = deepcopy(spec)
    alternative.pop("candidate_request_slots", None)
    if not val["passed"]:
        if not result["缺口"] or set(val["errors"]) != set(result["缺口"]):
            result["处理"] = "其他限制待复核"
            return result
        # Counterfactual only. Never count these tasks as hits on the source row.
        alternative["storyline"].update(change_mode="保持", change_term="")
    plan = plan_hierarchical_sample(alternative)
    result["处理"] = "原目标自动选题" if val["passed"] else "反事实对照，去除偏好修改要求"
    result["对照通过"] = plan["validation"]["passed"]
    ids = plan.get("stage3_matching_selection", {}).get("selected_ids", [])
    result["对照入选"] = [TASKS[k]["title"] for k in ids]
    result["请求缺额"] = sum(plan["validation"].get("shortage", {}).values())
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", help="显式启用联网盲审")
    ap.add_argument("--reviewer", help="分歧复核模型")
    ap.add_argument("--limit", type=int, default=144)
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    if not 1 <= args.limit <= 144 or (args.reviewer and not args.model):
        ap.error("限定一至一百四十四组，复核必须先指定盲审模型")
    if args.model and not args.output:
        ap.error("联网结果必须另指定输出路径")
    client = None
    if args.model:
        from src.pipeline.config import load_config
        from src.pipeline.llm_client import DashScopeClient
        cfg = load_config()
        client = DashScopeClient(cfg["llm"], Path(__file__).resolve().parents[2] / cfg["paths"]["cache_dir"])
    out = args.output or Path(__file__).with_name("规则审查明细.json")
    if args.model and out.exists():
        ap.error("模型审查需使用新文件")
    records = [audit(s, client, args.model, args.reviewer) for s in list(combinations())[:args.limit]]
    summary = dict(总数=len(records), 原目标通过=sum(r["原目标通过"] for r in records),
                   反事实可选题=sum(not r["原目标通过"] and bool(r.get("对照入选")) for r in records),
                   状态=dict(Counter(r["状态"] for r in records)))
    out.write_text(json.dumps(dict(统计=summary, 主审=args.model, 复核=args.reviewer, 明细=records),
                              ensure_ascii=False, indent=2), encoding="utf8")
    print(summary)


if __name__ == "__main__":
    main()

