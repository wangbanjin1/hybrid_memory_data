"""固定种子生成本地试跑报告和离线页面。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.assessment_plan.sampling_scheduler import ROWS, TASKS, pilot  # noqa: E402


def main():
    target = ROOT / "experiments/sampling_pilot/pilot_report.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.with_name("samples.jsonl").open("w", encoding="utf8", buffering=1) as out:

        def emit(sample):
            record = dict(
                k=sample.k,
                变化因子=sample.changes,
                组合=sample.plan,
                命中任务=[t for i, t in enumerate(TASKS) if sample.tasks >> i & 1],
            )
            out.write(json.dumps(record, ensure_ascii=False) + "\n")

        report = pilot(emit=emit)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    view = ROOT / "评测集可视化"
    page = view / "子页面/组合调度与覆盖.html"
    page.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(dict(配置=ROWS, 报告=report), ensure_ascii=False).replace("<", r"\u003c")
    template = (view / "组合调度与覆盖.html.tpl").read_text(encoding="utf8")
    page.write_text(template.replace("__DATA__", data), encoding="utf8")
    for group in ("增量调度", "纯随机"):
        for row in report[group]:
            sys.stdout.write(
                f"{group} {row['预算']} 条，叶子 {row['叶子数']}，"
                f"两两 {row['两两数']}，任务 {row['任务数']}，"
                f"变化桶 {list(row['变化桶'].values())}，"
                f"相似度 {row['平均相似度']:.4f}\n"
            )


if __name__ == "__main__":
    main()
