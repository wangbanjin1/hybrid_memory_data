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


def _clean_stage_a_item(ev: dict[str, Any]) -> dict[str, Any]:
    if ev["carrier"] == "ticket":
        tp = ev["ticket_payload"]
        ingested = tp.get("uploaded_at") or ev.get("uploaded_at") or ev["timestamp"]
        return {
            "node_id": ev["node_id"],
            "ingested_at": ingested,
            "occurred_at": tp.get("start_time") or ev.get("occurred_at") or ev["timestamp"],
            "carrier": "ticket",
            "input_modality": "structured_ticket",
            "ticket_payload": tp,
        }
    return {
        "node_id": ev["node_id"],
        "ingested_at": ev["timestamp"],
        "timestamp": ev["timestamp"],
        "carrier": "dialogue",
        "input_modality": ev.get("input_modality", "natural_language"),
        "venue": ev["venue"],
        "dialogue_turns": ev["dialogue_turns"],
    }


def _clean_stage_b_item(c: dict[str, Any], anchor_override: str | None = None) -> dict[str, Any]:
    return {
        "case_id": c["case_id"],
        "query_timestamp": c["query_timestamp"],
        "input_modality": c.get("input_modality", "natural_language"),
        "checkpoint_anchor": anchor_override or c.get("checkpoint_anchor", "StageA_End"),
        "user_turn1": c["user_turn1"],
        "is_e4_heldout": c.get("is_e4_heldout", False),
        "e4_stage_pair": c.get("e4_stage_pair"),
    }


def build_unidirectional_eval_stream(
    sample: dict[str, Any],
    *,
    agent_view: bool = True,
) -> list[dict[str, Any]]:
    """Build single-pass unidirectional stream: Stage A `write` (once) + Stage B `read_only` probes at anchors."""
    snaps = sample.get("multi_point_snapshots") or []
    idx_to_anchors: dict[int, list[str]] = {}
    for s in snaps:
        idx_to_anchors.setdefault(int(s["node_index"]), []).append(s["checkpoint_anchor"] if "checkpoint_anchor" in s else s["checkpoint_label"])

    anchor_probes: dict[str, list[dict[str, Any]]] = {}
    for c in sample.get("stage_b_eval_cases") or []:
        if c.get("e4_stage_pair"):
            for pair_anchor in c["e4_stage_pair"]:
                anchor_probes.setdefault(pair_anchor, []).append(c)
        else:
            anchor = c.get("checkpoint_anchor", "StageA_End")
            anchor_probes.setdefault(anchor, []).append(c)

    stream: list[dict[str, Any]] = []
    step_idx = 0
    events = sample["stage_a_events"]
    if agent_view:
        # Scheme B: deliver Stage A stream to Agent strictly in real arrival order (ingested_at = uploaded_at for tickets)
        # while placing each Stage B read_only checkpoint right after all events <= checkpoint index have arrived.
        indexed_items = [(i, _clean_stage_a_item(ev)) for i, ev in enumerate(events)]
        indexed_items.sort(key=lambda pair: (str(pair[1].get("ingested_at") or ""), pair[0]))
        max_pos_for_idx: dict[int, int] = {}
        seen_max = -1
        for pos, (orig_i, _) in enumerate(indexed_items):
            max_pos_for_idx[orig_i] = pos
        ckpt_emit_pos: dict[int, list[str]] = {}
        for orig_idx, anchors in idx_to_anchors.items():
            # Wait until every event up to orig_idx has arrived in arrival order
            gate_pos = max(max_pos_for_idx[k] for k in range(orig_idx + 1) if k in max_pos_for_idx)
            seen_max = max(seen_max, gate_pos)
            ckpt_emit_pos.setdefault(gate_pos, []).extend(anchors)
        for pos, (_, clean_payload) in enumerate(indexed_items):
            step_idx += 1
            stream.append({
                "step_index": step_idx,
                "stream_op": "write",
                "write_once": True,
                "allow_writeback": True,
                "ingested_at": clean_payload.get("ingested_at"),
                "payload": clean_payload,
            })
            for anchor in ckpt_emit_pos.get(pos, []):
                for c in anchor_probes.pop(anchor, []):
                    step_idx += 1
                    stream.append({
                        "step_index": step_idx,
                        "stream_op": "read_only",
                        "write_once": False,
                        "allow_writeback": False,
                        "checkpoint_anchor": anchor,
                        "payload": _clean_stage_b_item(c, anchor_override=anchor),
                    })
    else:
        for i, ev in enumerate(events):
            step_idx += 1
            stream.append({
                "step_index": step_idx,
                "stream_op": "write",
                "write_once": True,
                "allow_writeback": True,
                "payload": ev,
            })
            for anchor in idx_to_anchors.get(i, []):
                for c in anchor_probes.pop(anchor, []):
                    step_idx += 1
                    stream.append({
                        "step_index": step_idx,
                        "stream_op": "read_only",
                        "write_once": False,
                        "allow_writeback": False,
                        "checkpoint_anchor": anchor,
                        "payload": c,
                    })

    # Any remaining probes default to end-of-stream read_only
    for anchor, cases in anchor_probes.items():
        for c in cases:
            step_idx += 1
            stream.append({
                "step_index": step_idx,
                "stream_op": "read_only",
                "write_once": False,
                "allow_writeback": False,
                "checkpoint_anchor": anchor,
                "payload": _clean_stage_b_item(c, anchor_override=anchor) if agent_view else c,
            })
    return stream


def build_clean_agent_input_record(sample: dict[str, Any]) -> dict[str, Any]:
    """Strip ALL ground-truth fields to build a strictly isolated Agent-visible record (Stage A ordered by arrival time)."""
    clean_stage_a = sorted(
        (_clean_stage_a_item(ev) for ev in sample["stage_a_events"]),
        key=lambda x: str(x.get("ingested_at") or ""),
    )
    clean_stage_b = [_clean_stage_b_item(c) for c in sample["stage_b_eval_cases"]]
    return {
        "persona_id": sample["persona_id"],
        "partition": sample["partition"],
        "stage_a_events": clean_stage_a,
        "stage_b_queries": clean_stage_b,
        "evaluation_stream": build_unidirectional_eval_stream(sample, agent_view=True),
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
    from src.pipeline.eval_direction import bind_story
    for sample in samples:
        bind_story(sample,rule_engine)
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
    _atomic_write_json(
        run_dir / "read_only_env" / "rag_rules.json",
        rule_engine.export_rag_rules_document(resolved_cfg.get("capability_registry")),
    )

    # 2) Dual-view JSONL files grouped by partition (Dev / Eval / Held-out)
    by_split_agent: dict[str, list[dict[str, Any]]] = {}
    by_split_gold: dict[str, list[dict[str, Any]]] = {}
    for s in samples:
        sp = s["partition"]
        by_split_agent.setdefault(sp, []).append(build_clean_agent_input_record(s))
        gold_rec = dict(s)
        gold_rec["evaluation_stream"] = build_unidirectional_eval_stream(s, agent_view=False)
        by_split_gold.setdefault(sp, []).append(gold_rec)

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
        "stage_a_semi_structured_ratio": g3.get("stage_a_semi_structured_ratio", 0.0),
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
