"""按任务和请求分别导出可筛选的三方核对记录，不复制用户内容。"""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from scripts.joint_review import OUT
from src.pipeline.evidence_consistency import RULES, audit_case, catalogue


def collect():
    tasks = catalogue()
    if tasks.keys() != RULES.keys():
        raise ValueError("任务目录和检查清单未对齐")
    titles = {
        x["任务标识"]: x["任务"]
        for x in json.loads(Path("因子树/因子树.json").read_text(encoding="utf8"))["任务审核"]
    }
    stats = defaultdict(Counter)
    details = []
    for path in sorted(Path("runs/archived").glob("batch_0[4-7]*/eval_ground_truth/Eval.jsonl")):
        with path.open(encoding="utf-8-sig") as stream:
            for i, line in enumerate(stream, 1):
                row = json.loads(line)
                for j, c in enumerate(row["stage_b_eval_cases"], 1):
                    for tid in c.get("task_ids") or c["task_id"].split("+"):
                        result = audit_case(row, c, tid)
                        kind = "占位" if row["is_placeholder"] else "常规"
                        outcome = result["结论"]
                        eligible = (
                            kind == "常规" and not result["规划缺口"] and outcome == "结构检查通过"
                        )
                        details.append(
                            dict(
                                批次=path.parents[1].name[6:8],
                                包序号=i,
                                请求序号=j,
                                类型=kind,
                                任务=titles[tid],
                                任务来源=c.get("task_origin", "旧档未记"),
                                包级规划缺口="、".join(result["规划缺口"]) or "无",
                                必需引用数=len(c["gold_evidence_node_ids"]),
                                禁用引用数=len(c["forbidden_evidence_node_ids"]),
                                请求核对=outcome,
                                冲突="、".join(result["冲突"]),
                                待核="、".join(result["待核"]),
                                事实说明="；".join(result["事实"]),
                                联合候选="是" if eligible else "否",
                            )
                        )
                        stat = stats[tid]
                        stat[kind] += 1
                        stat[outcome] += 1
                        stat["规划"] += not result["规划缺口"]
                        stat["候选"] += eligible
    summary = []
    for tid, t in tasks.items():
        s = stats[tid]
        total = s["常规"] + s["占位"]
        summary.append(
            dict(
                任务=titles[tid],
                事实核对规则=RULES[tid],
                原始判据=t["check"],
                直接请求=total,
                占位=s["占位"],
                包级条件齐全=s["规划"],
                请求结构通过=s["结构检查通过"],
                冲突=s["冲突"],
                待核=s["待核"],
                常规联合候选=s["候选"],
                复核状态="历史未命中"
                if not total
                else "已有候选"
                if s["候选"]
                else "待补证据或规划",
            )
        )
    return summary, details


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    summary, details = collect()
    for name, rows in [("三方核对任务总表", summary), ("三方核对逐请求", details)]:
        with (OUT / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
