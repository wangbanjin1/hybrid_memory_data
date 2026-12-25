"""Publish verified native artifacts without rebuilding any sample fields."""

import json
import re
from datetime import datetime
from pathlib import Path
from shutil import copyfile
from typing import Any

from src.pipeline.qc_gate import verify_exported_dual_view_isolation


def _published_name(runs_dir: Path, summary: dict[str, Any], run_id: str | None) -> str:
    runs_dir.mkdir(parents=True, exist_ok=True)
    highest = 0
    for folder in runs_dir.iterdir():
        if not folder.is_dir():
            continue
        match = re.match(r"batch_([0-9]+)_", folder.name)
        if match:
            highest = max(highest, int(match[1]))
        manifest = folder / "manifest.json"
        if manifest.is_file():
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("rolling_batch_id") == summary["batch_id"]:
                return folder.name
    if run_id is not None:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id) or (runs_dir / run_id).exists():
            raise ValueError("发布目录名无效或已被其他批次占用")
        return run_id
    try:
        created = datetime.fromisoformat(str(summary.get("created_at")))
    except ValueError:
        created = datetime.now()
    return f"batch_{highest + 1:02d}_{created:%Y%m%d_%H%M%S}"


def publish_rolling_batch_to_studio(
    batch_dir: Path, runs_dir: Path, run_id: str | None = None
) -> Path:
    """按滚动批次标识原地更新，首次发布时分配递增序号。"""
    summary = json.loads((batch_dir / "batch.json").read_text(encoding="utf-8"))
    bid = str(summary["batch_id"])
    run_id = _published_name(runs_dir, summary, run_id)
    target = runs_dir / run_id
    for filename, split in (
        ("agent_view.jsonl", "agent_inputs"),
        ("eval_gt.jsonl", "eval_ground_truth"),
    ):
        dest = target / split / "Eval.jsonl"
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(batch_dir / filename, dest)
    errors = verify_exported_dual_view_isolation(target)
    if errors:
        raise ValueError(f"双视图隔离检查失败 {errors[:5]}")
    for src in (batch_dir / "read_only_env").iterdir():
        dest = target / "read_only_env" / src.name
        dest.parent.mkdir(exist_ok=True)
        copyfile(src, dest)
    for name in ("user_plans.json", "resolved_config.json", "qc_report.json"):
        copyfile(batch_dir / name, target / name)
    for name in ("run_summary.json", "manifest.json"):
        data = json.loads((batch_dir / name).read_text("utf8"))
        data.update(run_id=run_id, rolling_batch_id=bid)
        (target / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf8")
    return target
