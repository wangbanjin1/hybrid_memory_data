"""5-check automated quality validator for rendered hybrid memory samples."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def validate_sample(sample: dict[str, Any]) -> list[str]:
    """Return a list of QC violation messages (empty list means pass)."""
    errors: list[str] = []
    records = sample.get("records", [])
    unobs = set(sample.get("unobserved_dims", []))

    timestamps = [r["timestamp"] for r in records]
    if timestamps != sorted(timestamps):
        errors.append("non_monotonic_timestamps")

    for rec in records:
        nid = rec["node_id"]
        if rec["carrier"] == "ticket":
            t = rec.get("ticket_record", {})
            if "venue" in t or not t.get("cell_id"):
                errors.append(f"{nid}:ticket_location_violation")
            if "resolution_mode" in unobs and t.get("resolution") is not None:
                errors.append(f"{nid}:resolution_backfilled")
            if "stall_proxy.qoe_median" in unobs and t.get("avg_qoe") is not None:
                errors.append(f"{nid}:qoe_backfilled")
        else:
            turns = rec.get("dialogue_turns", [])
            if not turns or turns[-1].get("intent") != "Acknowledge":
                errors.append(f"{nid}:dialogue_missing_acknowledge")
            if rec["role"] == "reinforce":
                intents = [t.get("intent") for t in turns]
                if "Confirm_Slot" not in intents or len(turns) < 4:
                    errors.append(f"{nid}:reinforce_missing_confirm_slot")
            if any("46000" in t.get("content", "") for t in turns):
                errors.append(f"{nid}:dialogue_cell_id_leak")
            forbidden_t1 = [
                v
                for v in rec.get("isolated_views", {}).get("user_private_view", {}).get("turn1_forbidden_values", [])
                if v and v != "默认流畅"
            ]
            if turns and any(val in turns[0].get("content", "") for val in forbidden_t1):
                errors.append(f"{nid}:turn1_premature_disclosure")

        if rec["role"] == "noise" and rec["memory_snapshot_before"] != rec["gold_memory_state_after"]:
            errors.append(f"{nid}:noise_polluted_gold_state")

    return errors


def validate_dataset(dataset: dict[str, Any]) -> dict[str, Any]:
    """Run QC across all samples and return summary report."""
    failures: dict[str, list[str]] = {}
    for sample in dataset.get("samples", []):
        errs = validate_sample(sample)
        if errs:
            failures[sample["persona_id"]] = errs

    total = dataset.get("sample_count", 0)
    passed = total - len(failures)
    report = {
        "total_samples": total,
        "passed_samples": passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "failures": failures,
    }
    logger.info("QC report: %d/%d passed (pass_rate=%.2f%%)", passed, total, report["pass_rate"] * 100)
    return report
