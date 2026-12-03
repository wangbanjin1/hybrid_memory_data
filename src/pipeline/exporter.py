"""Atomic dual-view JSONL exporter + frozen read_only_env + manifest with hashes."""

from __future__ import annotations

import hashlib
import json
import logging
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.pipeline.config import REPO_ROOT
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _atomic_write_json(path: Path, data: Any) -> None:
    _atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))


def _atomic_write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    lines = [json.dumps(r, ensure_ascii=False, allow_nan=False) for r in rows]
    _atomic_write_text(path, "\n".join(lines) + ("\n" if lines else ""))


def _source_code_hashes() -> dict[str, str]:
    src_dir = REPO_ROOT / "src" / "pipeline"
    hashes: dict[str, str] = {}
    for py_file in sorted(src_dir.rglob("*.py")):
        rel = py_file.relative_to(REPO_ROOT).as_posix()
        hashes[rel] = hashlib.sha256(py_file.read_bytes()).hexdigest()[:16]
    return hashes


def build_clean_agent_input_record(sample: dict[str, Any]) -> dict[str, Any]:
    """Strip ALL ground-truth fields to build a strictly isolated Agent-visible record."""
    clean_stage_a: list[dict[str, Any]] = []
    for ev in sample["stage_a_events"]:
        if ev["carrier"] == "ticket":
            clean_stage_a.append({
                "node_id": ev["node_id"],
                "timestamp": ev["timestamp"],
                "carrier": "ticket",
                "ticket_payload": ev["ticket_payload"],
            })
        else:
            clean_stage_a.append({
                "node_id": ev["node_id"],
                "timestamp": ev["timestamp"],
                "carrier": "dialogue",
                "venue": ev["venue"],
                "dialogue_turns": ev["dialogue_turns"],
            })

    clean_stage_b = [
        {
            "case_id": c["case_id"],
            "query_timestamp": c["query_timestamp"],
            "input_modality": c.get("input_modality", "natural_language"),
            "checkpoint_anchor": c.get("checkpoint_anchor", "StageA_End"),
            "user_turn1": c["user_turn1"],
            "is_e4_heldout": c.get("is_e4_heldout", False),
            "e4_stage_pair": c.get("e4_stage_pair"),
        }
        for c in sample["stage_b_eval_cases"]
    ]
    return {
        "persona_id": sample["persona_id"],
        "partition": sample["partition"],
        "stage_a_events": clean_stage_a,
        "stage_b_queries": clean_stage_b,
    }


def export_run_artifacts(
    run_dir: Path,
    run_id: str,
    samples: list[dict[str, Any]],
    resolved_cfg: dict[str, Any],
    registry: dict[str, Any],
    rule_engine: BusinessRuleEngine,
    qc_report: dict[str, Any],
    llm_telemetry: dict[str, Any],
    user_plans: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Export dual-view JSONL splits, frozen read_only_env, per-user plans, manifest, and summary."""
    run_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write_json(run_dir / "resolved_config.json", resolved_cfg)
    if user_plans is not None:
        _atomic_write_json(run_dir / "user_plans.json", user_plans)

    # 1) Frozen read_only_env/ for Stage B yellow-zone mounting
    user_packages = {
        s["persona_id"]: {
            "package_tier": s["profile"]["package_tier"],
            "package_cn": s["profile"]["package_cn"],
            "mos_target": s["profile"]["mos_target"],
            "mos_baseline": s["profile"]["mos_baseline"],
            "allow_low_latency_boost": s["profile"].get("allow_low_latency_boost", False),
            "allow_uplink_boost": s["profile"].get("allow_uplink_boost", False),
        }
        for s in samples
    }
    _atomic_write_json(run_dir / "read_only_env" / "user_packages.json", user_packages)
    _atomic_write_json(run_dir / "read_only_env" / "rag_rules.json", rule_engine.export_rag_rules_document())

    # 2) Dual-view JSONL files grouped by partition (Dev / Eval / Held-out)
    by_split_agent: dict[str, list[dict[str, Any]]] = {}
    by_split_gold: dict[str, list[dict[str, Any]]] = {}
    for s in samples:
        sp = s["partition"]
        by_split_agent.setdefault(sp, []).append(build_clean_agent_input_record(s))
        by_split_gold.setdefault(sp, []).append(s)

    for sp in sorted(by_split_agent.keys()):
        _atomic_write_jsonl(run_dir / "agent_inputs" / f"{sp}.jsonl", by_split_agent[sp])
        _atomic_write_jsonl(run_dir / "eval_ground_truth" / f"{sp}.jsonl", by_split_gold[sp])

    # 3) QC report & run summary
    _atomic_write_json(run_dir / "qc_report.json", qc_report)

    g1 = qc_report["three_granularity"]["granularity_1_dimensions"]
    g2 = qc_report["three_granularity"]["granularity_2_sessions"]
    g3 = qc_report["three_granularity"]["granularity_3_storylines"]

    run_summary = {
        "run_id": run_id,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dry_run": not bool(resolved_cfg["llm"]["enabled"]),
        "all_passed": qc_report["all_passed"],
        "total_users": g3["total_unique_personas"],
        "total_sessions": g2["total_unique_sessions"],
        "split_user_counts": g3["split_user_counts"],
        "avg_ticket_ratio": g3["avg_ticket_ratio"],
        "actual_ratios": g2["actual_ratios"],
        "dimension_gap_count": len(g1["gaps"]),
        "covered_modes_count": g2["covered_modes_count"],
        "deterministic_errors": qc_report["total_deterministic_errors"],
        "reload_isolation_errors": len(qc_report.get("reload_isolation_errors") or []),
        "llm_audit_avg_score": qc_report.get("llm_semantic_audit", {}).get("avg_score"),
        "llm_usage": llm_telemetry.get("api_usage") or {},
        "gen_telemetry": llm_telemetry.get("generation") or {},
    }
    _atomic_write_json(run_dir / "run_summary.json", run_summary)

    # 4) Manifest with reproducibility hashes
    manifest = {
        "schema_version": resolved_cfg.get("schema_version", "3.1"),
        "run_id": run_id,
        "created_at_utc": run_summary["created_at_utc"],
        "python_version": platform.python_version(),
        "seed": resolved_cfg["seed"],
        "registry_source_hashes": registry.get("source_hashes") or {},
        "override_applied": registry.get("override_applied") or {},
        "config_sha256": hashlib.sha256(
            json.dumps(resolved_cfg, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:16],
        "code_hashes": _source_code_hashes(),
        "summary": run_summary,
    }
    _atomic_write_json(run_dir / "manifest.json", manifest)
    logger.info("Exported dual-view artifacts -> %s", run_dir)
    return run_summary
