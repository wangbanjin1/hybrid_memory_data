"""End-to-end dry-run pipeline, dual-view isolation, dashboard, and code-hygiene tests."""

from __future__ import annotations

import json
import re
from pathlib import Path

from src.pipeline.config import REPO_ROOT
from src.pipeline.runner import run_pipeline


def test_no_print_statements_in_pipeline_code() -> None:
    src_dir = REPO_ROOT / "src" / "pipeline"
    offenders: list[str] = []
    for py_file in src_dir.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        if re.search(r"(?m)^\s*print\(", text):
            offenders.append(str(py_file))
    assert offenders == [], f"Found disallowed print() in: {offenders}"


def test_minimal_20_dry_run_end_to_end(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    dash_root = tmp_path / "lavish"
    res = run_pipeline(
        preset_path="configs/presets/minimal_20.json",
        cli_overrides=[
            f"paths.runs_dir={json.dumps(str(runs_dir))}",
            f"paths.dashboard_root={json.dumps(str(dash_root))}",
        ],
        dry_run=True,
        run_id="test_minimal_20",
    )
    summary = res["summary"]
    assert summary["all_passed"] is True
    assert summary["total_users"] == 20
    assert summary["split_user_counts"] == {"Dev": 4, "Eval": 10, "Held-out": 6}
    assert summary["deterministic_errors"] == 0
    assert summary["reload_isolation_errors"] == 0
    assert summary["dimension_gap_count"] == 0

    run_dir = Path(res["run_dir"])
    assert (run_dir / "manifest.json").exists()
    assert (run_dir / "resolved_config.json").exists()
    assert (run_dir / "read_only_env" / "user_packages.json").exists()
    assert (run_dir / "read_only_env" / "rag_rules.json").exists()
    for sp in ("Dev", "Eval", "Held-out"):
        assert (run_dir / "agent_inputs" / f"{sp}.jsonl").exists()
        assert (run_dir / "eval_ground_truth" / f"{sp}.jsonl").exists()

    dash = Path(res["dashboard_path"])
    idx = Path(res["index_path"])
    assert dash.exists() and "混合记忆数据流水线监控看板" in dash.read_text(encoding="utf-8")
    assert idx.exists() and "test_minimal_20" in idx.read_text(encoding="utf-8")
