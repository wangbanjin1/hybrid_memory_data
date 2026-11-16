"""Step 2: enrich cleaned seed profiles into semantic persona skeletons."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from src.factor_registry import (
    FactorSpec,
    load_factor_table,
    load_selection_config,
    parse_l2_1_occupations,
    sample_factor_plan_with_audit,
)
from src.templates.factor_vocab import (
    APP_ALIAS_MAP,
    DEFAULT_OCCUPATION,
    OCCUPATION_RULES,
    PLAN_TIERS_GB,
    SENSORY_KQI_MAP,
    SPEECH_STYLE_BY_OCCUPATION,
    WINDOW_VENUE_POOLS,
)

logger = logging.getLogger(__name__)


def _infer_occupation(seed: dict[str, Any], valid_occupations: tuple[str, ...]) -> dict[str, Any]:
    """Infer L2-1 occupation archetype and validate against the factor table."""
    usage = seed["app_behavior"].get("app_usage_profile", {})
    freq_apps = seed["app_behavior"].get("frequent_apps", {})
    app_names = " ".join(freq_apps.keys())

    dominant_cat = max(usage, key=usage.get) if usage else "general"
    n_cells = float(seed.get("spatio_temporal", {}).get("mobility", {}).get("n_cells") or 0.0)
    workday_share = float(seed.get("spatio_temporal", {}).get("workday_vs_weekend", {}).get("workday_share") or 0.0)
    if "meeting" in app_names and dominant_cat not in ("live_streaming", "mobile_game"):
        dominant_cat = "meeting_office"
    elif n_cells >= 8 and dominant_cat in ("vod_streaming", "short_video", "general"):
        dominant_cat = "high_mobility_commute" if workday_share >= 0.8 else "night_mobility_driver"

    selected = dict(DEFAULT_OCCUPATION)
    for rule in OCCUPATION_RULES:
        if rule["category"] == dominant_cat:
            selected = dict(rule)
            break

    if selected["occupation"] not in valid_occupations:
        raise ValueError(f"Occupation {selected['occupation']!r} not in L2-1 factor table")
    return selected


def _select_plan_tier(daily_gb: float, addons: list[str]) -> dict[str, Any]:
    """Select L2-3 plan tier consistent with observed daily traffic (L2-7)."""
    est_monthly_gb = max(daily_gb, 0.2) * 30.0
    selected_gb = PLAN_TIERS_GB[-1]
    for tier in PLAN_TIERS_GB:
        if tier >= est_monthly_gb * 1.5:
            selected_gb = tier
            break
    vip_tier = "黄金" if selected_gb >= 100 else "标准"
    return {
        "data_cap_gb": selected_gb,
        "est_monthly_gb": round(est_monthly_gb, 2),
        "vip_tier": vip_tier,
        "addons": addons[:3],
    }


def _build_cell_venue_map(seed: dict[str, Any]) -> list[dict[str, Any]]:
    """Map desensitized CellId|window pairs to distinct realistic venues (L2-5 isolation)."""
    pairs = seed["spatio_temporal"].get("recurrent_cells", {}).get("pairs", {})
    sorted_pairs = sorted(pairs.items(), key=lambda kv: kv[1], reverse=True)[:4]

    bindings: list[dict[str, Any]] = []
    seen_windows: dict[str, int] = {}
    for pair_key, count in sorted_pairs:
        cell_id, _, window = pair_key.partition("|")
        win_key = window or "daytime"
        pool = WINDOW_VENUE_POOLS.get(win_key, WINDOW_VENUE_POOLS["daytime"])
        idx = seen_windows.get(win_key, 0)
        seen_windows[win_key] = idx + 1
        venue_name = pool[idx % len(pool)]
        bindings.append(
            {
                "ticket_cell_id": cell_id,
                "time_window": win_key,
                "observed_count": count,
                "dialogue_venue": venue_name,
            }
        )
    return bindings


def _build_aliases(seed: dict[str, Any]) -> dict[str, Any]:
    """Bind L2-12.2 colloquial aliases for frequent apps and sensory KQI words."""
    freq_apps = list(seed["app_behavior"].get("frequent_apps", {}).keys())
    app_aliases = {app: APP_ALIAS_MAP[app] for app in freq_apps if app in APP_ALIAS_MAP}
    return {
        "app_aliases": app_aliases,
        "sensory_kqi_map": dict(SENSORY_KQI_MAP),
    }


def _extract_profile_metrics(seed: dict[str, Any]) -> dict[str, float]:
    """Extract numeric profile signals used to couple factor selection weights."""
    st = seed.get("spatio_temporal", {})
    ne = seed.get("network_exp", {})
    return {
        "n_cells": float(st.get("mobility", {}).get("n_cells") or 0.0),
        "daily_sessions": float(st.get("dependency", {}).get("daily_sessions") or 0.0),
        "workday_share": float(st.get("workday_vs_weekend", {}).get("workday_share") or 0.0),
        "sessions_with_loss": float(ne.get("signal_edge", {}).get("sessions_with_loss") or 0.0),
    }


def enrich_seed_profile(
    seed: dict[str, Any],
    factor_specs: dict[str, FactorSpec],
    selection_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Convert one cleaned seed profile into a grounded semantic persona skeleton."""
    valid_occupations = parse_l2_1_occupations(factor_specs)
    occ = _infer_occupation(seed, valid_occupations)
    daily_gb = float(seed["spatio_temporal"].get("data_consumption", {}).get("daily_gb") or 0.0)
    plan = _select_plan_tier(daily_gb, list(occ.get("addons", [])))
    venue_bindings = _build_cell_venue_map(seed)
    aliases = _build_aliases(seed)
    profile_metrics = _extract_profile_metrics(seed)
    factor_plan, matched_rules = sample_factor_plan_with_audit(
        seed["seed_id"],
        factor_specs,
        seed["audit"]["unobserved_dims"],
        profile_metrics=profile_metrics,
        selection_config=selection_config,
    )
    speech_style = SPEECH_STYLE_BY_OCCUPATION.get(
        occ["occupation"],
        SPEECH_STYLE_BY_OCCUPATION["自媒体 UP 主"],
    )

    return {
        "persona_id": f"persona_{seed['source_user_id']}",
        "seed_id": seed["seed_id"],
        "factor_plan": factor_plan,
        "factor_selection_audit": {
            "strategy_version": (selection_config or {}).get("strategy_version", "v1_uniform_hash"),
            "profile_metrics": profile_metrics,
            "matched_rules": matched_rules,
        },
        "static_profile": {
            "occupation": occ["occupation"],
            "persona_summary": occ["persona_summary"],
            "speech_style": speech_style,
            "plan": plan,
            "device_fingerprint": seed["identity"]["device_fingerprint"],
        },
        "grounding_anchors": {
            "observed_window": seed["observed_window"],
            "app_usage_profile": seed["app_behavior"].get("app_usage_profile", {}),
            "frequent_apps": seed["app_behavior"].get("frequent_apps", {}),
            "active_hours": seed["spatio_temporal"].get("active_hours", {}),
            "workday_pattern": seed["spatio_temporal"].get("workday_vs_weekend", {}).get("pattern"),
            "latency_ms_median": seed["network_exp"].get("latency_profile", {}).get("median_ms"),
            "rat_5g_share": seed["network_exp"].get("rat_preference", {}).get("5g_share"),
        },
        "cell_venue_isolation": venue_bindings,
        "aliases": aliases,
        "unobserved_dims": seed["audit"]["unobserved_dims"],
    }


def _summarize_factor_coverage(skeletons: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Compute value counts for every factor dimension across all enriched personas."""
    coverage: dict[str, dict[str, int]] = {}
    for sk in skeletons:
        for f_key, f_val in sk["factor_plan"].items():
            bucket = coverage.setdefault(f_key, {})
            if isinstance(f_val, list):
                for item in f_val:
                    bucket[str(item)] = bucket.get(str(item), 0) + 1
            else:
                label = "None" if f_val is None else str(f_val)
                bucket[label] = bucket.get(label, 0) + 1
    return coverage


def enrich_seeds_file(
    input_path: Path,
    output_path: Path,
    factor_csv_path: Path | None = None,
    selection_config_path: Path | None = None,
) -> dict[str, Any]:
    """Load seed_profiles.json + two_layer_factors.csv and write persona_skeletons.json."""
    root = input_path.parent.parent.parent
    if factor_csv_path is None:
        factor_csv_path = input_path.parent.parent / "raw" / "two_layer_factors.csv"
    if selection_config_path is None:
        selection_config_path = root / "configs" / "factor_selection.json"

    factor_specs = load_factor_table(factor_csv_path)
    selection_config = load_selection_config(selection_config_path)

    payload = json.loads(input_path.read_text(encoding="utf-8"))
    seeds = payload.get("seeds", [])
    skeletons = [enrich_seed_profile(s, factor_specs, selection_config) for s in seeds]

    occ_dist: dict[str, int] = {}
    for sk in skeletons:
        occ = sk["static_profile"]["occupation"]
        occ_dist[occ] = occ_dist.get(occ, 0) + 1

    result = {
        "schema_version": "1.2",
        "source_file": input_path.name,
        "factor_table": factor_csv_path.name,
        "selection_strategy": selection_config.get("strategy_version", "v1_uniform_hash"),
        "persona_count": len(skeletons),
        "occupation_distribution": occ_dist,
        "personas": skeletons,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    assignments_path = output_path.parent / "factor_assignments.json"
    assignments_payload = {
        "strategy_version": result["selection_strategy"],
        "config_file": str(selection_config_path.name),
        "persona_count": len(skeletons),
        "factor_coverage": _summarize_factor_coverage(skeletons),
        "assignments": [
            {
                "persona_id": sk["persona_id"],
                "occupation": sk["static_profile"]["occupation"],
                "factor_selection_audit": sk["factor_selection_audit"],
                "factor_plan": sk["factor_plan"],
            }
            for sk in skeletons
        ],
    }
    assignments_path.write_text(json.dumps(assignments_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(
        "Enriched %d persona skeletons (%s) -> %s & %s",
        len(skeletons),
        result["selection_strategy"],
        output_path,
        assignments_path,
    )
    return result
