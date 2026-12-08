"""Strict declarative configuration loader, deep merger, CLI override, and validator (V3.1)."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any

from .expression_diversity import ALLOWED_KQI_EXPR_STYLES, ALLOWED_SPEECH_ACT_STYLES
from .time_expression import ALLOWED_TIME_EXPR_STYLES

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "configs" / "default.json"

REPLACE_DICT_KEYS = {
    "split_ratios",
    "input_modality_probs",
    "time_expr_style_probs",
    "speech_act_style_probs",
    "kqi_expr_style_probs",
    "noise_band_probs",
    "complexity_targets",
    "time_span_days_probs",
    "density_probs",
    "topology_probs",
    "target_by_package",
    "baseline_by_package",
    "packages",
    "businesses",
    "app_catalog",
    "formula_groups",
    "mapping",
    "capability_registry",
}

ALLOWED_INPUT_MODALITIES = {"natural_language", "semi_structured_3gpp_opt1"}


def _check_number(value: Any, name: str, lo: float = 0.0, hi: float = math.inf) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not (lo <= value <= hi)
    ):
        raise ValueError(f"INVALID_CONFIG_VALUE: {name}={value!r} (expected [{lo}, {hi}])")
    return float(value)


def _check_probs(table: dict[str, Any], name: str) -> None:
    if not table:
        raise ValueError(f"EMPTY_PROBABILITIES: {name}")
    total = 0.0
    for k, v in table.items():
        total += _check_number(v, f"{name}.{k}", 0.0, 1.0)
    if abs(total - 1.0) > 1e-3:
        raise ValueError(f"PROBABILITIES_MUST_SUM_TO_1: {name} sums to {total:.4f}")


def deep_merge(base: dict[str, Any], override: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Recursively merge override into base; fail fast on unknown config keys."""
    for key, value in override.items():
        if key not in base:
            raise ValueError(f"UNKNOWN_CONFIG_KEY: {prefix}{key}")
        if (
            isinstance(value, dict)
            and isinstance(base[key], dict)
            and key not in REPLACE_DICT_KEYS
        ):
            deep_merge(base[key], value, f"{prefix}{key}.")
        else:
            base[key] = copy.deepcopy(value)
    return base


def apply_cli_overrides(cfg: dict[str, Any], overrides: list[str]) -> dict[str, Any]:
    """Apply `--set dotted.path=json_value` overrides safely against existing schema."""
    for expr in overrides:
        if "=" not in expr:
            raise ValueError(f"INVALID_SET_EXPRESSION (expected key=value): {expr}")
        path_str, raw_val = expr.split("=", 1)
        parts = [p.strip() for p in path_str.split(".") if p.strip()]
        if not parts:
            raise ValueError(f"EMPTY_SET_KEY: {expr}")
        try:
            parsed = json.loads(raw_val)
        except json.JSONDecodeError:
            parsed = raw_val
        cursor: Any = cfg
        for p in parts[:-1]:
            if not isinstance(cursor, dict) or p not in cursor:
                raise ValueError(f"UNKNOWN_CONFIG_KEY: {path_str}")
            cursor = cursor[p]
        leaf = parts[-1]
        if not isinstance(cursor, dict) or leaf not in cursor:
            raise ValueError(f"UNKNOWN_CONFIG_KEY: {path_str}")
        cursor[leaf] = parsed
    return cfg


def validate_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Validate all configurable ratios, modalities, frequency bands, MOS baselines, and QC bounds."""
    ds = cfg["dataset"]
    if not isinstance(ds["max_users"], int) or ds["max_users"] < 1:
        raise ValueError("dataset.max_users must be a positive integer")
    _check_probs(ds["split_ratios"], "dataset.split_ratios")
    _check_number(ds["e4_user_ratio"], "dataset.e4_user_ratio", 0.0, 1.0)
    if ds["sessions_per_user"]["min"] < 1 or ds["sessions_per_user"]["max"] < ds["sessions_per_user"]["min"]:
        raise ValueError("dataset.sessions_per_user min/max invalid")

    ratios = cfg["ratios"]
    for key in ("requires_memory_ratio", "positive_ratio", "composite_ratio", "ticket_ratio_min", "typo_variant_rate", "optional_user_input_rate", "personalized_alias_reuse_rate"):
        if key in ratios:
            _check_number(ratios[key], f"ratios.{key}", 0.0, 1.0)
    _check_probs(ratios["input_modality_probs"], "ratios.input_modality_probs")
    unknown_mods = set(ratios["input_modality_probs"].keys()) - ALLOWED_INPUT_MODALITIES
    if unknown_mods:
        raise ValueError(f"UNSUPPORTED_INPUT_MODALITIES: {sorted(unknown_mods)}")
    if "time_expr_style_probs" in ratios:
        _check_probs(ratios["time_expr_style_probs"], "ratios.time_expr_style_probs")
        unknown_styles = set(ratios["time_expr_style_probs"].keys()) - ALLOWED_TIME_EXPR_STYLES
        if unknown_styles:
            raise ValueError(f"UNSUPPORTED_TIME_EXPR_STYLES: {sorted(unknown_styles)}")
    if "speech_act_style_probs" in ratios:
        _check_probs(ratios["speech_act_style_probs"], "ratios.speech_act_style_probs")
        unknown_acts = set(ratios["speech_act_style_probs"].keys()) - ALLOWED_SPEECH_ACT_STYLES
        if unknown_acts:
            raise ValueError(f"UNSUPPORTED_SPEECH_ACT_STYLES: {sorted(unknown_acts)}")
    if "kqi_expr_style_probs" in ratios:
        _check_probs(ratios["kqi_expr_style_probs"], "ratios.kqi_expr_style_probs")
        unknown_kqi = set(ratios["kqi_expr_style_probs"].keys()) - ALLOWED_KQI_EXPR_STYLES
        if unknown_kqi:
            raise ValueError(f"UNSUPPORTED_KQI_EXPR_STYLES: {sorted(unknown_kqi)}")
    _check_probs(ratios["noise_band_probs"], "ratios.noise_band_probs")
    for split_name, tiers in ratios["complexity_targets"].items():
        _check_probs(tiers, f"ratios.complexity_targets.{split_name}")

    ss = cfg["storyline_sampling"]
    _check_probs(ss["time_span_days_probs"], "storyline_sampling.time_span_days_probs")
    _check_probs(ss["density_probs"], "storyline_sampling.density_probs")
    _check_probs(ss["topology_probs"], "storyline_sampling.topology_probs")
    lo_n, hi_n = ss["short_noise_duration_min_range"]
    if lo_n < 1 or hi_n < lo_n:
        raise ValueError("storyline_sampling.short_noise_duration_min_range must be >= 1")

    bands = cfg["memory"]["frequency_bands"]
    for b_name in ("cold_start", "weak_confirm", "high_freq_fastpath"):
        if b_name not in bands or len(bands[b_name]) != 2:
            raise ValueError(f"memory.frequency_bands.{b_name} must be [lo, hi]")

    mos = cfg["business_rules"]["mos"]
    _check_probs(mos["weights"], "business_rules.mos.weights")
    for pkg in cfg["business_rules"]["packages"]:
        _check_number(mos["target_by_package"][pkg], f"mos.target_by_package.{pkg}", 1.0, 5.0)
        _check_number(mos["baseline_by_package"][pkg], f"mos.baseline_by_package.{pkg}", 1.0, 5.0)

    qc = cfg["qc"]
    _check_number(qc["cosine_dedup_threshold"], "qc.cosine_dedup_threshold", 0.5, 1.0)
    _check_number(qc["llm_audit_sample_rate"], "qc.llm_audit_sample_rate", 0.0, 1.0)
    _check_number(qc["llm_audit_min_score"], "qc.llm_audit_min_score", 1.0, 5.0)
    return cfg


def load_config(
    preset_path: str | Path | None = None,
    cli_overrides: list[str] | None = None,
    default_path: Path = DEFAULT_CONFIG_PATH,
) -> dict[str, Any]:
    """Load default config, merge optional preset and CLI overrides, then validate."""
    cfg = json.loads(default_path.read_text(encoding="utf-8"))
    if preset_path is not None:
        p = Path(preset_path)
        if not p.is_absolute():
            p = REPO_ROOT / p
        override = json.loads(p.read_text(encoding="utf-8"))
        deep_merge(cfg, override)
    if cli_overrides:
        apply_cli_overrides(cfg, cli_overrides)
    return validate_config(cfg)


def resolve_repo_path(path_str: str) -> Path:
    """Resolve relative paths against repository root; leave absolute paths intact."""
    p = Path(path_str)
    return p if p.is_absolute() else (REPO_ROOT / p)
