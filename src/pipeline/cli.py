"""Command-line interface for hybrid_memory_data configurable pipeline."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from src.pipeline.config import load_config, resolve_repo_path
from src.pipeline.dashboard_builder import build_and_write_dashboards
from src.pipeline.logging_setup import configure_logging
from src.pipeline.qa_workbench_builder import build_and_write_qa_workbench
from src.pipeline.registry_sync import load_effective_registry
from src.pipeline.runner import run_pipeline

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.pipeline",
        description="Configurable hybrid ticket + multi-turn dialogue memory dataset pipeline.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync-registry", help="Sync Excel dimension tables into configs/dimensions_registry.json")
    p_sync.add_argument("--preset", default=None, help="Optional preset config path")
    p_sync.add_argument("--force", action="store_true", help="Force re-parse even if Excel hashes are unchanged")

    p_run = sub.add_parser("run", help="Run full configurable pipeline end-to-end")
    p_run.add_argument("--preset", default="configs/presets/minimal_20.json", help="Preset config JSON path")
    p_run.add_argument("--dry-run", action="store_true", help="Offline skeleton/QC/dashboard check without LLM API calls")
    p_run.add_argument("--run-id", default=None, help="Explicit run identifier (defaults to timestamp)")
    p_run.add_argument("--force-sync", action="store_true", help="Force re-syncing Excel dimension tables")
    p_run.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="KEY=VAL",
        help="Override any config parameter via dotted path (e.g. --set ratios.positive_ratio=0.7)",
    )

    p_dash = sub.add_parser("dashboard", help="Rebuild 4-panel dashboard from an existing run directory")
    p_dash.add_argument("--run-id", required=True, help="Existing run_id under runs/")
    return parser


def _rebuild_dashboard(run_id: str) -> int:
    cfg = load_config()
    run_dir = resolve_repo_path(cfg["paths"]["runs_dir"]) / run_id
    if not run_dir.exists():
        logger.error("Run directory not found: %s", run_dir)
        return 2
    resolved_cfg = json.loads((run_dir / "resolved_config.json").read_text(encoding="utf-8"))
    qc_report = json.loads((run_dir / "qc_report.json").read_text(encoding="utf-8"))
    run_summary = json.loads((run_dir / "run_summary.json").read_text(encoding="utf-8"))
    registry = load_effective_registry(resolved_cfg, force_sync=False)
    samples = []
    for jf in sorted((run_dir / "eval_ground_truth").glob("*.jsonl")):
        for line in jf.read_text(encoding="utf-8").splitlines():
            if line.strip():
                samples.append(json.loads(line))
    dashboard_root = resolve_repo_path(resolved_cfg["paths"]["dashboard_root"])
    build_and_write_dashboards(
        dashboard_root,
        run_id,
        samples,
        resolved_cfg,
        registry,
        qc_report,
        run_summary,
    )
    user_plans_path = run_dir / "user_plans.json"
    if user_plans_path.exists():
        user_plans = json.loads(user_plans_path.read_text(encoding="utf-8"))
        build_and_write_qa_workbench(
            dashboard_root,
            run_id,
            samples,
            resolved_cfg,
            registry,
            qc_report,
            run_summary,
            user_plans,
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    args = build_parser().parse_args(argv)
    if args.command == "sync-registry":
        cfg = load_config(preset_path=args.preset)
        reg = load_effective_registry(cfg, force_sync=args.force)
        logger.info("Effective registry ready: %d dimensions", len(reg["minimal_dimensions"]))
        return 0
    if args.command == "dashboard":
        return _rebuild_dashboard(args.run_id)
    if args.command == "run":
        result = run_pipeline(
            preset_path=args.preset,
            cli_overrides=args.set,
            dry_run=args.dry_run,
            run_id=args.run_id,
            force_sync=args.force_sync,
        )
        return 0 if result["summary"]["all_passed"] else 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
