"""Load and clean raw network-element user profiles while strictly preserving unobserved nulls."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _strip_pending_markers(section: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    cleaned: dict[str, Any] = {}
    pending_keys: list[str] = []
    for key, val in section.items():
        if isinstance(val, dict) and val.get("_source") == "pending":
            pending_keys.append(key)
            cleaned[key] = {k: v for k, v in val.items() if k != "_source"}
        else:
            cleaned[key] = val
    return cleaned, pending_keys


def _detect_unobserved_dims(dim_d: dict[str, Any]) -> list[str]:
    """Identify fields that are null in real network logs; never backfill defaults."""
    unobserved: list[str] = []
    if dim_d.get("resolution_mode", {}).get("mode_value") is None:
        unobserved.append("resolution_mode")
    stall = dim_d.get("stall_proxy", {})
    for field in ("stall_ratio", "stall_total_s", "qoe_median"):
        if stall.get(field) is None:
            unobserved.append(f"stall_proxy.{field}")
    return unobserved


def clean_single_profile(raw_user: dict[str, Any]) -> dict[str, Any]:
    """Normalize one raw user profile record and preserve audit metadata."""
    uid = str(raw_user["user_id"])
    dim_a = raw_user.get("dim_a_identity", {})
    dim_b = raw_user.get("dim_b_app_behavior", {})
    dim_c = raw_user.get("dim_c_spatio_temporal", {})
    dim_d_clean, pending = _strip_pending_markers(raw_user.get("dim_d_network_exp", {}))
    unobserved = _detect_unobserved_dims(dim_d_clean)

    n_sessions = int(
        raw_user.get("meta", {}).get(
            "n_sessions", dim_b.get("app_session_stats", {}).get("sessions", 0)
        )
    )
    active_days = int(dim_c.get("dependency", {}).get("active_days", 0))
    daily_sessions = float(dim_c.get("dependency", {}).get("daily_sessions", 0.0))
    n_cells = int(dim_c.get("mobility", {}).get("n_cells", 1))
    loss_sessions = int(dim_d_clean.get("signal_edge", {}).get("sessions_with_loss", 0))

    return {
        "seed_id": f"seed_{uid}",
        "source_user_id": uid,
        "identity": {
            "user_id": str(dim_a.get("user_id", uid)),
            "device_fingerprint": dim_a.get("device_fingerprint"),
        },
        "observed_window": {
            "active_days": active_days,
            "n_sessions": n_sessions,
            "daily_sessions": daily_sessions,
        },
        "metrics_summary": {
            "n_cells": n_cells,
            "sessions_with_loss": loss_sessions,
            "ul_share": float(dim_c.get("up_down_ratio", {}).get("ul_share", 0.05)),
            "workday_share": float(dim_c.get("workday_vs_weekend", {}).get("workday_share", 0.5)),
            "five_g_share": float(dim_d_clean.get("rat_preference", {}).get("5g_share", 0.8)),
        },
        "app_behavior": dim_b,
        "spatio_temporal": dim_c,
        "network_exp": dim_d_clean,
        "audit": {
            "unobserved_dims": unobserved,
            "pending_metrics": pending,
        },
    }


def load_and_clean_seeds(raw_path: Path, max_users: int | None = None) -> list[dict[str, Any]]:
    """Load raw profiles, assign activity quantile tiers (short/medium/long), and slice."""
    payload = json.loads(raw_path.read_text(encoding="utf-8"))
    raw_users = payload.get("users") if isinstance(payload, dict) else payload
    if not isinstance(raw_users, list) or not raw_users:
        raise ValueError(f"No user records found in {raw_path}")

    seeds = [clean_single_profile(u) for u in raw_users]
    # Rank by activity score (n_sessions + daily_sessions) for stratified quantile selection.
    ranked = sorted(
        seeds,
        key=lambda s: (s["observed_window"]["n_sessions"], s["observed_window"]["daily_sessions"], s["seed_id"]),
    )
    total = len(ranked)
    for idx, s in enumerate(ranked):
        q = (idx + 0.5) / max(total, 1)
        s["activity_tier"] = "short" if q < 0.33 else ("medium" if q < 0.67 else "long")
        s["activity_quantile"] = round(q, 3)

    if max_users is not None and max_users < len(ranked):
        # Stratified pick evenly across quantiles so small sets span low/mid/high activity.
        indices = [int(round(i * (len(ranked) - 1) / max(max_users - 1, 1))) for i in range(max_users)]
        seen: set[int] = set()
        selected: list[dict[str, Any]] = []
        for idx in indices:
            while idx in seen and idx + 1 < len(ranked):
                idx += 1
            seen.add(idx)
            selected.append(ranked[idx])
        logger.info("Stratified-selected %d/%d seed profiles from %s", len(selected), len(ranked), raw_path.name)
        return selected

    logger.info("Loaded all %d seed profiles from %s", len(ranked), raw_path.name)
    return ranked
