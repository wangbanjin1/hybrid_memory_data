"""Excel parser, deterministic 5D probability engine, and non-destructive override merger
for the 5-slot intent expression specification (docs/意图表达维度推导.xlsx).
"""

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
from src.pipeline.exporter import _atomic_write_json

logger = logging.getLogger(__name__)

# Declarative rule-matching conditions keyed by rule/multiplier id (matches Sheet 1 rows 30..34 & 38..43).
FORBIDDEN_RULE_PREDICATES: dict[str, tuple[tuple[str, str], ...]] = {
    "规则1": (("A", "A2"), ("C", "C3")),
    "规则2": (("A", "A2"), ("D", "D3")),
    "规则3": (("A", "A2"), ("E", "E3")),
    "规则4": (("A", "A2"), ("E", "E4")),
    "规则5": (("A", "A2"), ("E", "E1a")),
}

SYNERGY_RULE_PREDICATES: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "倍率1": (("A", ("A1",)), ("B", ("B3",)), ("E", ("E2",))),
    "倍率2": (("A", ("A1",)), ("D", ("D2",)), ("E", ("E3",))),
    "倍率3": (("A", ("A2",)), ("C", ("C1",)), ("E", ("E1b",))),
    "倍率4": (("B", ("B1",)), ("E", ("E2",))),
    "倍率5": (("A", ("A1",)), ("C", ("C3",)), ("E", ("E1a", "E1b"))),
    "倍率6": (("A", ("A1",)), ("D", ("D2",)), ("E", ("E1a", "E1b"))),
}

SLOT_PREFIX_MAP: dict[str, str] = {
    "① 话语铺垫（可选）": "P1",
    "② 诉求主干（必选·互斥）": "P2",
    "③ 信息完整与呈现（必选）": "P3",
    "④ 句式与语气修饰（可选）": "P4",
    "⑤ 发送节奏与表层噪声（可叠加）": "P5",
    "正交·业务内容槽位（与表达公式相乘）": "B0",
}

DEFAULT_OVERRIDE_SCHEMA: dict[str, Any] = {
    "description": "Non-destructive local & distillation overrides for intent expression spec",
    "state_weight_overrides": {},
    "forbidden_rule_overrides": {},
    "synergy_multiplier_overrides": {},
    "base_sample_total": None,
    "high_freq_threshold": None,
    "factor_status_overrides": {},
    "custom_factors": [],
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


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


def _unwrap_if_valid_formula(val: Any) -> str:
    s = _clean_cell(val)
    if not s.startswith("="):
        return s
    m = re.search(r'=\s*IF\([^,]+,\s*"(.*)"\s*,\s*"[^"]*"\s*\)', s)
    if m:
        return m.group(1).replace('""', '"').strip()
    return s


def _find_sheet(wb: openpyxl.Workbook, prefix: str) -> Any:
    for name in wb.sheetnames:
        if name.startswith(prefix):
            return wb[name]
    raise ValueError(f"Workbook missing sheet starting with '{prefix}': {wb.sheetnames}")


def _parse_sheet1(ws: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    axes_order: list[str] = []
    axes_map: dict[str, dict[str, Any]] = {}
    for r in range(10, 27):
        dim_name = _clean_cell(ws.cell(r, 1).value)
        key = _clean_cell(ws.cell(r, 2).value)
        label = _clean_cell(ws.cell(r, 3).value)
        if not key or not label:
            continue
        axis_code = key[0]
        if axis_code not in axes_map:
            axes_order.append(axis_code)
            axes_map[axis_code] = {"axis_code": axis_code, "axis_name": dim_name, "states": []}
        raw_w = ws.cell(r, 4).value
        weight = float(raw_w) if raw_w is not None else 0.0
        axes_map[axis_code]["states"].append({
            "key": key,
            "label": label,
            "weight": weight,
            "normalized_weight": 0.0,
            "business_def": _clean_cell(ws.cell(r, 6).value),
            "slot_mapping": _clean_cell(ws.cell(r, 7).value),
        })
    axes = [axes_map[c] for c in axes_order]

    forbidden_rules: list[dict[str, Any]] = []
    for r in range(30, 35):
        rid = _clean_cell(ws.cell(r, 1).value)
        if not rid:
            continue
        enabled_raw = _clean_cell(ws.cell(r, 4).value)
        forbidden_rules.append({
            "id": rid,
            "combination": _clean_cell(ws.cell(r, 2).value),
            "enabled": enabled_raw in ("是", "True", "true", "1", "yes"),
            "reason": _clean_cell(ws.cell(r, 5).value),
        })

    synergy_rules: list[dict[str, Any]] = []
    for r in range(38, 44):
        sid = _clean_cell(ws.cell(r, 1).value)
        if not sid:
            continue
        raw_m = ws.cell(r, 4).value
        synergy_rules.append({
            "id": sid,
            "condition": _clean_cell(ws.cell(r, 2).value),
            "multiplier": float(raw_m) if raw_m is not None else 1.0,
            "reason": _clean_cell(ws.cell(r, 5).value),
        })

    formula_slots: list[dict[str, Any]] = []
    for r in range(16, 22):
        slot_name = _clean_cell(ws.cell(r, 9).value)
        if not slot_name:
            continue
        formula_slots.append({
            "slot": slot_name,
            "description": _clean_cell(ws.cell(r, 10).value),
            "source": _clean_cell(ws.cell(r, 11).value),
        })
    return axes, forbidden_rules, synergy_rules, formula_slots


def _parse_sheet3(ws: Any) -> list[dict[str, Any]]:
    factors: list[dict[str, Any]] = []
    for r in range(8, ws.max_row + 1):
        fid = _clean_cell(ws.cell(r, 1).value)
        label = _clean_cell(ws.cell(r, 5).value)
        if not fid or not label:
            continue
        source_status = _clean_cell(ws.cell(r, 2).value)
        factors.append({
            "id": fid,
            "source_status": source_status,
            "formula_slot": _clean_cell(ws.cell(r, 3).value),
            "subcategory": _clean_cell(ws.cell(r, 4).value),
            "label": label,
            "decision_basis": _clean_cell(ws.cell(r, 6).value),
            "linked_axes": _clean_cell(ws.cell(r, 7).value),
            "example": _clean_cell(ws.cell(r, 8).value),
            "is_custom": False,
        })
    return factors


def _parse_sheet4(ws: Any) -> tuple[int, list[dict[str, Any]]]:
    raw_total = ws.cell(2, 16).value
    try:
        base_total = max(1, int(float(raw_total))) if raw_total is not None else 1000
    except (TypeError, ValueError):
        base_total = 1000

    combos: list[dict[str, Any]] = []
    for r in range(4, ws.max_row + 1):
        combo_key = _clean_cell(ws.cell(r, 7).value)
        if not combo_key or "|" not in combo_key:
            continue
        parts = [p.strip() for p in combo_key.split("|")]
        if len(parts) != 5:
            continue
        combos.append({
            "index": int(ws.cell(r, 1).value or (r - 3)),
            "combo_key": combo_key,
            "keys": {"A": parts[0], "B": parts[1], "C": parts[2], "D": parts[3], "E": parts[4]},
            "labels": {
                "A": _clean_cell(ws.cell(r, 2).value),
                "B": _clean_cell(ws.cell(r, 3).value),
                "C": _clean_cell(ws.cell(r, 4).value),
                "D": _clean_cell(ws.cell(r, 5).value),
                "E": _clean_cell(ws.cell(r, 6).value),
            },
            "sample_utterance": _clean_cell(ws.cell(r, 14).value),
            "slot_constraint": _unwrap_if_valid_formula(ws.cell(r, 15).value),
        })
    return base_total, combos


def parse_expression_derivation_workbook(excel_path: Path) -> dict[str, Any]:
    """Parse docs/意图表达维度推导.xlsx into a structured, versioned JSON spec."""
    wb = openpyxl.load_workbook(excel_path, data_only=False)
    ws1 = _find_sheet(wb, "1_五维模型与规则")
    ws3 = _find_sheet(wb, "3_细粒度因子全表")
    ws4 = _find_sheet(wb, "附_360组合计算底表")

    axes, forbidden_rules, synergy_rules, formula_slots = _parse_sheet1(ws1)
    factors = _parse_sheet3(ws3)
    base_total, combos = _parse_sheet4(ws4)

    spec: dict[str, Any] = {
        "schema_version": "1.0",
        "synced_at": _utc_now(),
        "source_excel": str(excel_path),
        "source_sha256": _sha256_file(excel_path),
        "base_sample_total": base_total,
        "high_freq_threshold": 0.70,
        "formula_slots": formula_slots,
        "axes": axes,
        "forbidden_rules": forbidden_rules,
        "synergy_rules": synergy_rules,
        "factors": factors,
        "combinations": combos,
    }
    return recompute_expression_spec(spec)


def recompute_expression_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Deterministically normalize weights, evaluate 360 combos, quotas, Top 15, and summary."""
    out = copy.deepcopy(spec)
    state_norm: dict[str, float] = {}
    for axis in out.get("axes") or []:
        states = axis.get("states") or []
        total_w = sum(max(0.0, float(s.get("weight", 0.0))) for s in states)
        for s in states:
            w = max(0.0, float(s.get("weight", 0.0)))
            norm = (w / total_w) if total_w > 0 else 0.0
            s["weight"] = round(w, 6)
            s["normalized_weight"] = round(norm, 6)
            state_norm[s["key"]] = norm

    enabled_forb = {r["id"] for r in (out.get("forbidden_rules") or []) if r.get("enabled")}
    syn_mult = {r["id"]: float(r.get("multiplier", 1.0)) for r in (out.get("synergy_rules") or [])}
    base_total = max(1, int(out.get("base_sample_total") or 1000))
    threshold = float(out.get("high_freq_threshold") or 0.70)

    combos = out.get("combinations") or []
    total_adj = 0.0
    for c in combos:
        ks = c["keys"]
        is_forb = any(
            all(ks.get(ax) == val for ax, val in FORBIDDEN_RULE_PREDICATES.get(rid, ()))
            for rid in enabled_forb
            if rid in FORBIDDEN_RULE_PREDICATES
        )
        c["valid"] = not is_forb
        c["status"] = "有效" if c["valid"] else "不合理冲突"
        base_p = 1.0
        for ax in ("A", "B", "C", "D", "E"):
            base_p *= state_norm.get(ks.get(ax, ""), 0.0)
        mult = 1.0
        for sid, conds in SYNERGY_RULE_PREDICATES.items():
            if all(ks.get(ax) in allowed for ax, allowed in conds):
                mult *= syn_mult.get(sid, 1.0)
        adj = base_p * mult if c["valid"] else 0.0
        c["base_prob"] = round(base_p, 8)
        c["multiplier"] = round(mult, 4)
        c["adjusted_weight"] = round(adj, 8)
        total_adj += adj

    for c in combos:
        c["final_prob"] = round((c["adjusted_weight"] / total_adj) if total_adj > 0 else 0.0, 8)

    # Sort descending by final_prob to assign dynamic cumulative 70% high-freq tier
    valid_sorted = sorted([c for c in combos if c["valid"]], key=lambda x: x["final_prob"], reverse=True)
    cum = 0.0
    for c in combos:
        if not c["valid"]:
            c["tier"] = "排除"
            c["suggested_quota"] = 0
    for c in valid_sorted:
        c["tier"] = "核心高频" if cum < threshold - 1e-9 else "少见保底"
        cum += c["final_prob"]
        c["suggested_quota"] = max(1, int(round(c["final_prob"] * base_total)))

    # Top 15 summary
    top_15: list[dict[str, Any]] = []
    top_cum = 0.0
    for rank, c in enumerate(valid_sorted[:15], 1):
        top_cum += c["final_prob"]
        top_15.append({
            "rank": rank,
            "combo_key": c["combo_key"],
            "labels": c["labels"],
            "final_prob": c["final_prob"],
            "cum_prob": round(top_cum, 6),
            "suggested_quota": c["suggested_quota"],
            "tier": c["tier"],
        })

    # Factor counts
    factors = out.get("factors") or []
    slot_counts: dict[str, int] = {}
    status_counts: dict[str, int] = {}
    basis_counts: dict[str, int] = {}
    for f in factors:
        sl = f.get("formula_slot") or "未归类"
        st = f.get("source_status") or "未知"
        bs = f.get("decision_basis") or "未知"
        slot_counts[sl] = slot_counts.get(sl, 0) + 1
        status_counts[st] = status_counts.get(st, 0) + 1
        basis_counts[bs] = basis_counts.get(bs, 0) + 1

    core_combos = [c for c in combos if c["tier"] == "核心高频"]
    tail_combos = [c for c in combos if c["tier"] == "少见保底"]
    out["top_15"] = top_15
    out["summary"] = {
        "theoretical_combinations": len(combos),
        "forbidden_combinations": sum(1 for c in combos if not c["valid"]),
        "valid_combinations": len(valid_sorted),
        "core_high_freq_count": len(core_combos),
        "core_high_freq_prob": round(sum(c["final_prob"] for c in core_combos), 6),
        "core_high_freq_quota": sum(c["suggested_quota"] for c in core_combos),
        "long_tail_count": len(tail_combos),
        "long_tail_prob": round(sum(c["final_prob"] for c in tail_combos), 6),
        "long_tail_quota": sum(c["suggested_quota"] for c in tail_combos),
        "total_suggested_quota": sum(c["suggested_quota"] for c in valid_sorted),
        "total_prob_check": round(sum(c["final_prob"] for c in combos), 6),
        "factor_total": len(factors),
        "factor_by_status": status_counts,
        "factor_by_slot": slot_counts,
        "factor_by_basis": basis_counts,
    }
    return out


def allocate_next_factor_id(factors: list[dict[str, Any]], formula_slot: str) -> str:
    """Allocate the next never-reused stable factor ID (e.g. P2_043) for a given slot."""
    prefix = SLOT_PREFIX_MAP.get(formula_slot, "P2")
    max_num = 0
    pat = re.compile(rf"^{re.escape(prefix)}_(\d+)$")
    for f in factors:
        m = pat.match(str(f.get("id") or ""))
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{prefix}_{max_num + 1:03d}"


def read_expression_override(override_path: Path) -> dict[str, Any]:
    if not override_path.exists():
        return copy.deepcopy(DEFAULT_OVERRIDE_SCHEMA)
    raw = json.loads(override_path.read_text(encoding="utf-8"))
    merged = copy.deepcopy(DEFAULT_OVERRIDE_SCHEMA)
    merged.update(raw)
    return merged


def apply_expression_override(base_spec: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Merge non-destructive local/distillation overrides onto the synced Excel spec."""
    spec = copy.deepcopy(base_spec)

    weight_ov = override.get("state_weight_overrides") or {}
    for axis in spec.get("axes") or []:
        for st in axis.get("states") or []:
            if st["key"] in weight_ov:
                st["weight"] = float(weight_ov[st["key"]])

    forb_ov = override.get("forbidden_rule_overrides") or {}
    for rule in spec.get("forbidden_rules") or []:
        if rule["id"] in forb_ov:
            rule["enabled"] = bool(forb_ov[rule["id"]])

    syn_ov = override.get("synergy_multiplier_overrides") or {}
    for rule in spec.get("synergy_rules") or []:
        if rule["id"] in syn_ov:
            rule["multiplier"] = float(syn_ov[rule["id"]])

    if override.get("base_sample_total") is not None:
        spec["base_sample_total"] = max(1, int(override["base_sample_total"]))
    if override.get("high_freq_threshold") is not None:
        spec["high_freq_threshold"] = min(0.99, max(0.10, float(override["high_freq_threshold"])))

    status_ov = override.get("factor_status_overrides") or {}
    existing_ids: set[str] = set()
    for f in spec.get("factors") or []:
        existing_ids.add(f["id"])
        if f["id"] in status_ov:
            f["source_status"] = str(status_ov[f["id"]])

    for cf in override.get("custom_factors") or []:
        cid = str(cf.get("id") or "").strip()
        if not cid or cid in existing_ids:
            continue
        item = copy.deepcopy(cf)
        item["is_custom"] = True
        if cid in status_ov:
            item["source_status"] = str(status_ov[cid])
        spec["factors"].append(item)
        existing_ids.add(cid)

    spec["override_applied"] = True
    return recompute_expression_spec(spec)


def sync_expression_spec_from_excel(cfg: dict[str, Any]) -> dict[str, Any]:
    """Force parse docs/意图表达维度推导.xlsx and atomically write configs/expression_spec.json."""
    paths = cfg.get("paths") or {}
    excel_rel = (paths.get("excel_sources") or {}).get("expression_derivation") or "docs/意图表达维度推导.xlsx"
    spec_rel = paths.get("expression_spec_file") or "configs/expression_spec.json"
    excel_path = resolve_repo_path(excel_rel)
    spec_path = resolve_repo_path(spec_rel)
    if not excel_path.exists():
        raise FileNotFoundError(f"Expression derivation Excel not found: {excel_path}")
    spec = parse_expression_derivation_workbook(excel_path)
    _atomic_write_json(spec_path, spec)
    logger.info(
        "Synced expression spec from %s -> %s (%d factors, %d valid combos)",
        excel_path.name,
        spec_path.name,
        spec["summary"]["factor_total"],
        spec["summary"]["valid_combinations"],
    )
    return spec


def load_effective_expression_spec(cfg: dict[str, Any], *, force_sync: bool = False) -> dict[str, Any]:
    """Load effective expression spec (auto-syncing from Excel if needed + applying local overrides)."""
    paths = cfg.get("paths") or {}
    spec_rel = paths.get("expression_spec_file") or "configs/expression_spec.json"
    ov_rel = paths.get("expression_spec_override_file") or "configs/expression_spec_override.json"
    spec_path = resolve_repo_path(spec_rel)
    ov_path = resolve_repo_path(ov_rel)

    if force_sync or not spec_path.exists():
        base_spec = sync_expression_spec_from_excel(cfg)
    else:
        base_spec = json.loads(spec_path.read_text(encoding="utf-8"))

    override = read_expression_override(ov_path)
    return apply_expression_override(base_spec, override)
