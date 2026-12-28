"""逐故事线评估历史结束时的记忆。输入为按 persona_id 索引的记忆快照 JSON。"""
import argparse
import json
from pathlib import Path

from src.pipeline.history_checks import history_checks, score_history_check


def evaluate(batch, predictions=None):
    seen = set()
    for path in sorted((batch / "eval_ground_truth").glob("*.jsonl")):
        with path.open(encoding="utf-8") as source:
            for line in source:
                if not line.strip():
                    continue
                sample = json.loads(line)
                uid = sample["persona_id"]
                if uid in seen:
                    raise ValueError(f"故事线编号重复 {uid}")
                seen.add(uid)
                for check in history_checks(sample):
                    if predictions is not None:
                        check["passed"] = score_history_check(check, predictions.get(uid) or {})
                    yield check


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--predictions", type=Path, help="历史结束时的模型记忆，缺失的故事线计为未通过")
    args = parser.parse_args()
    snapshots = json.loads(args.predictions.read_text("utf8")) if args.predictions else None
    if args.predictions and not isinstance(snapshots, dict):
        parser.error("请按故事线编号提供记忆快照")
    if not (args.batch / "eval_ground_truth").is_dir():
        parser.error("找不到批次真值目录")
    for item in evaluate(args.batch, snapshots):
        print(json.dumps(item, ensure_ascii=False))
