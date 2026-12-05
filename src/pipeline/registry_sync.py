"""Live Excel dimension-table parser + non-destructive local override merger."""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import openpyxl

from src.pipeline.config import resolve_repo_path

logger = logging.getLogger(__name__)

# Declarative behavior bindings per dimension code (editable/overridable via dimensions_override.json).
DEFAULT_DIMENSION_BINDINGS: dict[str, dict[str, Any]] = {
    "M1": {
        "enabled": True,
        "quota_weight": 1.0,
        "evaluatable_in_stage_b": True,
        "default_requires_memory": True,
        "positive_primitive": "m1_preference_promotion",
        "negative_primitive": "m1_noise_and_passive_reject",
        "pos_complexity": "small_model",
        "neg_complexity": "large_model",
        "interaction_modes_pos": ["I1.3"],
        "interaction_modes_neg": ["I1.5", "I2.1"],
        "table2_tags_pos": ["S1.1", "L2.4"],
        "table2_tags_neg": ["L2.3", "L5.1"],
    },
    "M2": {
        "enabled": True,
        "quota_weight": 1.0,
        "evaluatable_in_stage_b": True,
        "default_requires_memory": True,
        "positive_primitive": "m2_ttl_and_explicit_update",
        "negative_primitive": "m2_stale_or_cross_scope_leak",
        "pos_complexity": "large_model",
        "neg_complexity": "large_model",
        "interaction_modes_pos": ["I1.3", "I2.5"],
        "interaction_modes_neg": ["I1.3", "I3.3"],
        "table2_tags_pos": ["S2.1", "L2.4"],
        "table2_tags_neg": ["L2.4", "L3.3"],
    },
    "M3": {
        "enabled": True,
        "quota_weight": 0.0,
        "evaluatable_in_stage_b": False,
        "cross_cutting_capability": True,
        "default_requires_memory": True,
        "positive_primitive": "m3_targeted_memory_retrieval",
        "negative_primitive": "m3_irrelevant_frr_nir_guard",
        "pos_complexity": "small_model",
        "neg_complexity": "rule",
        "interaction_modes_pos": ["I1.3"],
        "interaction_modes_neg": ["I1.1"],
        "table2_tags_pos": ["S1.1", "L2.4"],
        "table2_tags_neg": ["L1.1"],
    },
    "F1": {
        "enabled": True,
        "quota_weight": 1.0,
        "evaluatable_in_stage_b": True,
        "default_requires_memory": True,
        "positive_primitive": "f1_episodic_time_quality_ref",
        "negative_primitive": "f1_ambiguous_or_unexecuted_ref",
        "pos_complexity": "large_model",
        "neg_complexity": "large_model",
        "interaction_modes_pos": ["I1.3"],
        "interaction_modes_neg": ["I2.2", "I2.10"],
        "table2_tags_pos": ["S2.2", "L2.5"],
        "table2_tags_neg": ["L2.3", "L2.5"],
    },
    "F2": {
        "enabled": True,
        "quota_weight": 1.0,
        "evaluatable_in_stage_b": True,
        "default_requires_memory": True,
        "positive_primitive": "f2_alias_and_scoped_pref",
        "negative_primitive": "f2_cold_start_no_guess",
        "pos_complexity": "small_model",
        "neg_complexity": "small_model",
        "interaction_modes_pos": ["I1.3"],
        "interaction_modes_neg": ["I2.1", "I1.1"],
        "table2_tags_pos": ["L3.2", "L3.3"],
        "table2_tags_neg": ["L5.1", "L1.1"],
    },
    "F3": {
        "enabled": True,
        "quota_weight": 1.0,
        "evaluatable_in_stage_b": True,
        "default_requires_memory": True,
        "positive_primitive": "f3_procedural_clarify_and_route",
        "negative_primitive": "f3_forbidden_boundary_no_overapply",
        "pos_complexity": "large_model",
        "neg_complexity": "large_model",
        "interaction_modes_pos": ["I2.2", "I2.10"],
        "interaction_modes_neg": ["I1.1", "I1.3"],
        "table2_tags_pos": ["S1.1", "L3.3"],
        "table2_tags_neg": ["L1.2"],
    },
    "I1": {
        "enabled": True,
        "quota_weight": 1.0,
        "evaluatable_in_stage_b": True,
        "default_requires_memory": False,
        "positive_primitive": "i1_exact_and_concurrent_parse",
        "negative_primitive": "i1_negation_protect_and_tradeoff",
        "pos_complexity": "rule",
        "neg_complexity": "large_model",
        "interaction_modes_pos": ["I1.1", "I1.2"],
        "interaction_modes_neg": ["I1.1", "I1.2"],
        "table2_tags_pos": ["S1.1", "L1.1", "S1.2"],
        "table2_tags_neg": ["L1.3", "S3.2"],
    },
    "I2": {
        "enabled": True,
        "quota_weight": 1.0,
        "evaluatable_in_stage_b": True,
        "default_requires_memory": False,
        "positive_primitive": "i2_indirect_pragmatic_and_clarify",
        "negative_primitive": "i2_hypothetical_consult_no_exec",
        "pos_complexity": "large_model",
        "neg_complexity": "large_model",
        "interaction_modes_pos": ["I2.9", "I2.1"],
        "interaction_modes_neg": ["I1.5"],
        "table2_tags_pos": ["L3.4", "L3.5"],
        "table2_tags_neg": ["L2.3"],
    },
    "I3": {
        "enabled": True,
        "quota_weight": 1.0,
        "evaluatable_in_stage_b": True,
        "default_requires_memory": False,
        "positive_primitive": "i3_mos_negotiate_and_multiturn_revise",
        "negative_primitive": "i3_ood_chitchat_and_midturn_switch",
        "pos_complexity": "small_model",
        "neg_complexity": "large_model",
        "interaction_modes_pos": ["I2.6", "I3.4"],
        "interaction_modes_neg": ["I1.4", "I2.11", "I3.5"],
        "table2_tags_pos": ["L4.4", "L4.1"],
        "table2_tags_neg": ["L4.5", "L4.6"],
    },
    "E4": {
        "enabled": True,
        "quota_weight": 0.6,
        "evaluatable_in_stage_b": True,
        "default_requires_memory": True,
        "positive_primitive": "e4_stage_gain_generalize",
        "negative_primitive": "e4_stage_gain_counterexample",
        "pos_complexity": "large_model",
        "neg_complexity": "large_model",
        "interaction_modes_pos": ["I1.3"],
        "interaction_modes_neg": ["I1.1"],
        "table2_tags_pos": ["L2.4", "L3.3"],
        "table2_tags_neg": ["L1.2"],
    },
}

# Aggregate E1-E3 are computed across the full run rather than single standalone tasks.
AGGREGATE_ONLY_DIMENSIONS = {"E1", "E2", "E3"}
# Cross-cutting capabilities (e.g. M3 retrieval) are observed on every Stage B case via process logs rather than standalone primary tasks.
CROSS_CUTTING_CAPABILITY_DIMENSIONS = {"M3"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _clean_cell(val: Any) -> str:
    if val is None:
        return ""
    return re.sub(r"\s+", " ", str(val)).strip()


def _parse_minimal_eval_workbook(path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    dims: list[dict[str, Any]] = []
    current_module = ""
    for r in range(3, ws.max_row + 1):
        mod = _clean_cell(ws.cell(r, 1).value)
        if mod:
            current_module = mod
        code = _clean_cell(ws.cell(r, 2).value)
        name = _clean_cell(ws.cell(r, 3).value)
        if not code or not name:
            continue
        binding = copy.deepcopy(DEFAULT_DIMENSION_BINDINGS.get(code, {
            "enabled": code not in AGGREGATE_ONLY_DIMENSIONS,
            "quota_weight": 0.0 if code in AGGREGATE_ONLY_DIMENSIONS else 0.8,
            "evaluatable_in_stage_b": code not in AGGREGATE_ONLY_DIMENSIONS,
            "default_requires_memory": True,
            "positive_primitive": "generic_positive",
            "negative_primitive": "generic_negative",
            "pos_complexity": "small_model",
            "neg_complexity": "large_model",
            "interaction_modes_pos": ["I1.3"],
            "interaction_modes_neg": ["I2.1"],
            "table2_tags_pos": ["S1.1"],
            "table2_tags_neg": ["L5.1"],
        }))
        dims.append({
            "code": code,
            "module": current_module,
            "name": name,
            "aisf_intersection": _clean_cell(ws.cell(r, 4).value),
            "scenarios": _clean_cell(ws.cell(r, 5).value),
            "metrics": _clean_cell(ws.cell(r, 6).value),
            "notes": _clean_cell(ws.cell(r, 7).value),
            **binding,
        })

    metrics_glossary: list[dict[str, Any]] = []
    if len(wb.sheetnames) > 1:
        ws2 = wb[wb.sheetnames[1]]
        for r in range(3, ws2.max_row + 1):
            m_name = _clean_cell(ws2.cell(r, 1).value)
            if not m_name:
                continue
            metrics_glossary.append({
                "name": m_name,
                "direction": _clean_cell(ws2.cell(r, 2).value),
                "rule": _clean_cell(ws2.cell(r, 3).value),
                "example": _clean_cell(ws2.cell(r, 4).value),
            })
    return dims, metrics_glossary


def _parse_unified_workbook(path: Path) -> dict[str, Any]:
    wb = openpyxl.load_workbook(path, data_only=True)
    result: dict[str, Any] = {
        "storyline_factors": [],
        "expression_variants": [],
        "style_rules": [],
        "interaction_modes": [],
        "simulator_personas": [],
    }
    # Sheet 1: Storyline factors (G1.1 - U9.1)
    ws1 = wb[wb.sheetnames[0]]
    cat, major = "", ""
    for r in range(3, ws1.max_row + 1):
        c1 = _clean_cell(ws1.cell(r, 1).value)
        if c1:
            cat = c1
        code = _clean_cell(ws1.cell(r, 2).value)
        c3 = _clean_cell(ws1.cell(r, 3).value)
        if c3:
            major = c3
        if not code:
            continue
        result["storyline_factors"].append({
            "code": code,
            "category": cat,
            "major_dim": major,
            "sub_dim": _clean_cell(ws1.cell(r, 4).value),
            "granularity": _clean_cell(ws1.cell(r, 5).value),
            "values": _clean_cell(ws1.cell(r, 6).value),
            "construction_logic": _clean_cell(ws1.cell(r, 7).value),
            "eval_role": _clean_cell(ws1.cell(r, 8).value),
        })

    # Sheet 2: Intent elements & expression variants (S1.1 - L6.2 + synthesis rules)
    ws2 = wb[wb.sheetnames[1]]
    mod, major = "", ""
    in_rules = False
    for r in range(3, ws2.max_row + 1):
        c1 = _clean_cell(ws2.cell(r, 1).value)
        if "数据合成与表达采样硬规范" in c1:
            in_rules = True
            continue
        if in_rules:
            if c1 and c1 != "规范模块":
                result["style_rules"].append({
                    "module": c1,
                    "benchmark": _clean_cell(ws2.cell(r, 3).value),
                    "detail": " | ".join(
                        x for x in (_clean_cell(ws2.cell(r, col).value) for col in range(4, 10)) if x
                    ),
                })
            continue
        if c1:
            mod = c1
        code = _clean_cell(ws2.cell(r, 2).value)
        c4 = _clean_cell(ws2.cell(r, 4).value)
        if c4:
            major = c4
        if not code:
            continue
        result["expression_variants"].append({
            "code": code,
            "module": mod,
            "source": _clean_cell(ws2.cell(r, 3).value),
            "major_dim": major,
            "sub_dim": _clean_cell(ws2.cell(r, 5).value),
            "values": _clean_cell(ws2.cell(r, 6).value),
            "examples": _clean_cell(ws2.cell(r, 7).value),
            "eval_role": _clean_cell(ws2.cell(r, 8).value),
            "construct_required": _clean_cell(ws2.cell(r, 9).value),
        })

    # Sheet 4: 21 Interaction modes + 6 ClarifyMT-Bench simulator personas
    if len(wb.sheetnames) >= 4:
        ws4 = wb[wb.sheetnames[3]]
        turn_group = ""
        in_personas = False
        for r in range(3, ws4.max_row + 1):
            c1 = _clean_cell(ws4.cell(r, 1).value)
            if "模拟用户压力画像库" in c1:
                in_personas = True
                continue
            if in_personas:
                if c1 and not c1.startswith("模拟用户画像"):
                    result["simulator_personas"].append({
                        "name": c1,
                        "typical_turns": _clean_cell(ws4.cell(r, 3).value),
                        "behavior": _clean_cell(ws4.cell(r, 4).value),
                    })
                continue
            if c1:
                turn_group = c1
            code = _clean_cell(ws4.cell(r, 2).value)
            if not code:
                continue
            result["interaction_modes"].append({
                "code": code,
                "turn_group": turn_group,
                "source": _clean_cell(ws4.cell(r, 3).value),
                "name": _clean_cell(ws4.cell(r, 4).value),
                "transaction": _clean_cell(ws4.cell(r, 5).value),
                "flow": _clean_cell(ws4.cell(r, 6).value),
                "eval_role": _clean_cell(ws4.cell(r, 7).value),
                "simulator_rule": _clean_cell(ws4.cell(r, 8).value),
            })
    return result


def sync_registry_from_excel(cfg: dict[str, Any], force: bool = False) -> dict[str, Any]:
    """Sync both Excel workbooks into configs/dimensions_registry.json when hashes change."""
    reg_path = resolve_repo_path(cfg["paths"]["registry_file"])
    min_path = resolve_repo_path(cfg["paths"]["excel_sources"]["minimal_eval"])
    uni_path = resolve_repo_path(cfg["paths"]["excel_sources"]["unified_tables"])

    missing = [str(p) for p in (min_path, uni_path) if not p.exists()]
    if missing:
        if cfg["registry"].get("fail_if_excel_missing") or not reg_path.exists():
            raise FileNotFoundError(f"Missing Excel dimension source(s): {missing}")
        logger.warning("Excel source missing (%s); reusing checked-in registry %s", missing, reg_path)
        return json.loads(reg_path.read_text(encoding="utf-8"))

    hashes = {"minimal_eval": _sha256_file(min_path), "unified_tables": _sha256_file(uni_path)}
    if not force and reg_path.exists():
        existing = json.loads(reg_path.read_text(encoding="utf-8"))
        if existing.get("source_hashes") == hashes:
            logger.info("Dimensions registry up-to-date (hashes unchanged).")
            return existing

    dims, metrics = _parse_minimal_eval_workbook(min_path)
    unified = _parse_unified_workbook(uni_path)
    registry = {
        "schema_version": "3.0",
        "synced_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_files": {"minimal_eval": str(min_path), "unified_tables": str(uni_path)},
        "source_hashes": hashes,
        "minimal_dimensions": dims,
        "metrics_glossary": metrics,
        **unified,
    }
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    reg_path.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(
        "Synced registry -> %s (%d dims, %d storyline factors, %d expression variants, %d modes)",
        reg_path,
        len(dims),
        len(unified["storyline_factors"]),
        len(unified["expression_variants"]),
        len(unified["interaction_modes"]),
    )
    return registry


def load_effective_registry(cfg: dict[str, Any], force_sync: bool = False) -> dict[str, Any]:
    """Load registry (auto-syncing Excel if enabled) and merge non-destructive local overrides."""
    if cfg["registry"].get("auto_sync_from_excel", True) or force_sync:
        base = sync_registry_from_excel(cfg, force=force_sync)
    else:
        reg_path = resolve_repo_path(cfg["paths"]["registry_file"])
        base = json.loads(reg_path.read_text(encoding="utf-8"))

    effective = copy.deepcopy(base)
    ov_path = resolve_repo_path(cfg["paths"]["override_file"])
    if not ov_path.exists():
        return effective

    ov = json.loads(ov_path.read_text(encoding="utf-8"))
    disabled = set(ov.get("disabled_dimensions") or [])
    dim_overrides: dict[str, dict[str, Any]] = ov.get("dimension_overrides") or {}

    by_code: dict[str, dict[str, Any]] = {}
    for d in effective["minimal_dimensions"]:
        code = d["code"]
        if code in dim_overrides:
            d.update(dim_overrides[code])
        if code in disabled:
            d["enabled"] = False
        by_code[code] = d

    for custom in ov.get("custom_dimensions") or []:
        code = custom["code"]
        entry = copy.deepcopy(custom)
        entry.setdefault("enabled", True)
        entry.setdefault("evaluatable_in_stage_b", True)
        entry.setdefault("quota_weight", 1.0)
        if code in disabled:
            entry["enabled"] = False
        by_code[code] = entry

    effective["minimal_dimensions"] = list(by_code.values())

    mode_overrides: dict[str, dict[str, Any]] = ov.get("mode_overrides") or {}
    modes_by_code: dict[str, dict[str, Any]] = {}
    for m in effective.get("interaction_modes") or []:
        mcode = m["code"]
        if mcode in mode_overrides:
            m.update(mode_overrides[mcode])
        modes_by_code[mcode] = m
    for cm in ov.get("custom_modes") or []:
        modes_by_code[cm["code"]] = copy.deepcopy(cm)
    effective["interaction_modes"] = list(modes_by_code.values())

    effective["override_applied"] = {
        "disabled": sorted(disabled),
        "overridden": sorted(dim_overrides.keys()),
        "custom_added": [c["code"] for c in (ov.get("custom_dimensions") or [])],
        "modes_overridden": sorted(mode_overrides.keys()),
        "custom_modes_added": [c["code"] for c in (ov.get("custom_modes") or [])],
    }
    return effective
