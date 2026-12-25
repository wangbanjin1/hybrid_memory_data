"""Generate a rolling batch in the same SQLite ledger used by EvalBench Studio."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.pipeline.rolling import generate  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-cases", type=int, default=4)
    parser.add_argument("--runs-dir", type=Path, default=ROOT / "runs")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--use-llm", action="store_true")
    args = parser.parse_args()
    result = generate(
        args.runs_dir / "rolling",
        args.count,
        args.seed,
        "use_llm" if args.use_llm else "dry_run",
        max_cases=args.max_cases,
    )
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
