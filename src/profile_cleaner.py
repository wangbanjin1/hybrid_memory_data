"""Clean raw network-element user profiles into seed anchors and record unobserved fields."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def _collect_pending_and_clean(section: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Strip `_source: 'pending'` markers and return cleaned metrics plus pending keys."""
    cleaned: dict[str, Any] = {}
    pending_keys: list[str] = []
    for key, val in section.items():
        if isinstance(val, dict) and val.get("_source") == "pending":
            pending_keys.append(key)
            cleaned[key] = {k: v for k, v in val.items() if k != "_source"}
        else:
            cleaned[key] = val
    return cleaned, pending_keys


def _collect_unobserved(dim_d: dict[str, Any]) -> list[str]:
    """Identify network-experience fields whose measured values are None."""
    unobserved: list[str] = []
    if dim_d.get("resolution_mode", {}).get("mode_value") is None:
        unobserved.append("resolution_mode")
    stall = dim_d.get("stall_proxy", {})
    for field in ("stall_ratio", "stall_total_s", "qoe_median"):
        if stall.get(field) is None:
            unobserved.append(f"stall_proxy.{field}")
    return unobserved


def clean_user_profile(raw_user: dict[str, Any]) -> dict[str, Any]:
    """Clean one raw user record into a structured seed profile with audit metadata."""
    user_id = raw_user["user_id"]
    dim_a = raw_user.get("dim_a_identity", {})
    dim_b = raw_user.get("dim_b_app_behavior", {})
    dim_c = raw_user.get("dim_c_spatio_temporal", {})
    dim_d_raw = raw_user.get("dim_d_network_exp", {})

    dim_d_clean, pending_keys = _collect_pending_and_clean(dim_d_raw)
    unobserved = _collect_unobserved(dim_d_clean)

    sessions = raw_user.get("meta", {}).get(
        "n_sessions", dim_b.get("app_session_stats", {}).get("sessions", 0)
    )
    active_days = dim_c.get("dependency", {}).get("active_days", 0)

    return {
        "seed_id": f"seed_{user_id}",
        "source_user_id": user_id,
        "identity": {
            "user_id": dim_a.get("user_id", user_id),
            "device_fingerprint": dim_a.get("device_fingerprint"),
        },
        "observed_window": {
            "active_days": active_days,
            "n_sessions": sessions,
        },
        "app_behavior": dim_b,
        "spatio_temporal": dim_c,
        "network_exp": dim_d_clean,
        "audit": {
            "unobserved_dims": unobserved,
            "pending_metrics": pending_keys,
        },
    }


def clean_profiles_file(input_path: Path, output_path: Path) -> dict[str, Any]:
    """Load raw user_profiles.json, clean all users, and write seed_profiles.json."""
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    raw_users = payload.get("users", [])
    seeds = [clean_user_profile(u) for u in raw_users]

    unobserved_counts: dict[str, int] = {}
    for seed in seeds:
        for dim in seed["audit"]["unobserved_dims"]:
            unobserved_counts[dim] = unobserved_counts.get(dim, 0) + 1

    result = {
        "schema_version": "1.0",
        "source_file": input_path.name,
        "seed_count": len(seeds),
        "summary": {
            "unobserved_counts": unobserved_counts,
            "session_range": [
                min((s["observed_window"]["n_sessions"] for s in seeds), default=0),
                max((s["observed_window"]["n_sessions"] for s in seeds), default=0),
            ],
        },
        "seeds": seeds,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Cleaned %d seed profiles -> %s", len(seeds), output_path)
    return result
