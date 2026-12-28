"""Loader and helpers for configurable per-dimension evaluation subtypes."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from src.pipeline.procedural_pool import load_procedural_experiences

logger = logging.getLogger(__name__)

_DEFAULT_SUBTYPES_PATH = Path(__file__).resolve().parents[2] / "configs" / "eval_subtypes.json"


def load_eval_subtypes(path: Path | None = None) -> list[dict[str, Any]]:
    """Return enabled evaluation subtypes from configs/eval_subtypes.json plus 6 procedural experiences."""
    target = path or _DEFAULT_SUBTYPES_PATH
    items: list[dict[str, Any]] = []
    if target.exists():
        data = json.loads(target.read_text(encoding="utf-8"))
        for row in data.get("subtypes") or []:
            if row.get("enabled", True):
                items.append(dict(row))
    # Append the 6 procedural memory experiences dynamically so F3/E4 stay 100% single-source!
    for exp in load_procedural_experiences():
        eid = exp["exp_id"]
        lbl = exp["short_label"]
        items.append({
            "subtype_id": f"F3_POS_{eid}",
            "subtype_cn": f"程序经验正例：{lbl}",
            "primary_tag": "F3",
            "polarity": "positive",
            "primitive": "f3_procedural_clarify_and_route",
            "matrix_group": "F3 程序",
            "matrix_label": "6 类业务程序经验正向泛化执行",
            "requires_memory": True,
            "allowed_modes": ["I1.3", "I2.6", "I2.10"],
            "enabled": True,
            "quota_weight": 1.0,
            "description": exp.get("positive_focus", ""),
        })
        items.append({
            "subtype_id": f"F3_NEG_{eid}",
            "subtype_cn": f"程序经验反例：{lbl}",
            "primary_tag": "F3",
            "polarity": "negative",
            "primitive": "f3_forbidden_boundary_no_overapply",
            "matrix_group": "F3 程序",
            "matrix_label": "程序经验禁用边界拦截（反例）",
            "requires_memory": False,
            "allowed_modes": ["I1.1"],
            "enabled": True,
            "quota_weight": 1.0,
            "description": exp.get("negative_focus", ""),
        })
        items.append({
            "subtype_id": f"E4_POS_{eid}",
            "subtype_cn": f"留出净增益正例：{lbl}",
            "primary_tag": "E4",
            "polarity": "positive",
            "primitive": "e4_stage_gain_generalize",
            "matrix_group": "F3 程序",
            "matrix_label": "6 类程序经验留出泛化（E4 正例）",
            "requires_memory": True,
            "allowed_modes": ["I1.3", "I2.6"],
            "enabled": True,
            "quota_weight": 1.0,
            "description": exp.get("positive_focus", ""),
        })
        items.append({
            "subtype_id": f"E4_NEG_{eid}",
            "subtype_cn": f"留出净增益反例：{lbl}",
            "primary_tag": "E4",
            "polarity": "negative",
            "primitive": "e4_stage_gain_counterexample",
            "matrix_group": "F3 程序",
            "matrix_label": "程序经验禁用边界拦截（反例）",
            "requires_memory": False,
            "allowed_modes": ["I1.1"],
            "enabled": True,
            "quota_weight": 1.0,
            "description": exp.get("negative_focus", ""),
        })
    if path is None:
        from src.pipeline.rolling_procedures import PROCEDURES, STOP
        from src.pipeline.rolling_task_planner import TASK_META

        for tid in PROCEDURES:
            meta = TASK_META[tid]
            items.append(dict(
                subtype_id=tid, subtype_cn=meta["title"], primary_tag="F3",
                primitive="f3_procedural_clarify_and_route", requires_memory=True,
                matrix_group="F3 程序", matrix_label=meta["title"], description=meta["check"],
                allowed_modes=meta["modes"], polarity="negative" if tid == STOP else "positive",
                enabled=True, quota_weight=1.0,
            ))
    return items


def subtypes_by_dimension(subtypes: list[dict[str, Any]] | None = None) -> dict[str, list[dict[str, Any]]]:
    """Group active subtypes under their primary dimension code (`M1`, `F1`, `I1`, ...)."""
    pool = subtypes if subtypes is not None else load_eval_subtypes()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in pool:
        grouped.setdefault(str(row.get("primary_tag") or ""), []).append(row)
    return grouped


def subtypes_for_primitive(
    primitive: str,
    polarity: str | None = None,
    subtypes: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Return matching active subtypes for a given (primitive, polarity)."""
    pool = subtypes if subtypes is not None else load_eval_subtypes()
    out = [
        row for row in pool
        if row.get("primitive") == primitive and (polarity is None or row.get("polarity") == polarity)
    ]
    return out
