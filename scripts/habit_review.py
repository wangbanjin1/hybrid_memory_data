"""复核历史包的高频任务，不改写归档。"""

import csv
import json
from pathlib import Path

from scripts.joint_review import OUT
from src.assessment_plan.evidence_paths import inspect_conditions
from src.pipeline.habit_evidence import HABIT, audit_habit


def replay():
    tasks = json.loads(Path("configs/assessment_plan/tasks.json").read_text(encoding="utf8"))
    for path in sorted(Path("runs/archived").glob("batch_0[4-7]*/eval_ground_truth/Eval.jsonl")):
        with path.open(encoding="utf-8-sig") as stream:
            for pack, line in enumerate(stream, 1):
                row = json.loads(line)
                for pos, case in enumerate(row["stage_b_eval_cases"], 1):
                    if case["task_id"] != HABIT:
                        continue
                    result = audit_habit(row, case)
                    _, gaps = inspect_conditions(tasks[HABIT], row["factor_paths"])
                    result["检查提示"] = "、".join(result["检查提示"])
                    yield dict(
                        批次=path.parents[1].name[6:8],
                        包序号=pack,
                        请求序号=pos,
                        任务来源=case.get("task_origin", "旧档未记"),
                        包级条件缺口="、".join(gaps) or "无",
                        **result,
                    )


def main():
    OUT.mkdir(exist_ok=True)
    rows = list(replay())
    with (OUT / "高频习惯逐请求溯源.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
