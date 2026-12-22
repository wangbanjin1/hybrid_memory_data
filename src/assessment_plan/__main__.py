"""Run a JSON planning experiment without importing the generation pipeline."""

import argparse
import json
import sys
from pathlib import Path

from .planner import plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.output and args.output.resolve() == args.job.resolve():
        parser.error("输出不能覆盖输入")
    result = plan(json.loads(args.job.read_text(encoding="utf-8-sig")))
    data = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(data + "\n", encoding="utf8")
    else:
        sys.stdout.buffer.write((data + "\n").encode("utf8"))


if __name__ == "__main__":
    main()
