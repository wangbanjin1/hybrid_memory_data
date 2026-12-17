"""Service layer for the 5-slot intent expression specification and distillation overrides."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from src.pipeline.config import load_config
from src.pipeline.exporter import _atomic_write_json
from src.pipeline.expression_sampler import sample_expression_plan
from src.pipeline.expression_spec_sync import (
    SLOT_PREFIX_MAP,
    allocate_next_factor_id,
    load_effective_expression_spec,
    read_expression_override,
)
from src.web.errors import NotFoundError, ValidationAppError

logger = logging.getLogger(__name__)


class ExpressionSpecService:
    """Manages versioned expression spec sync, live parameter tuning, and distillation factor promotion."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root

    def _override_path(self) -> Path:
        return self.repo_root / "configs" / "expression_spec_override.json"

    def get_effective_spec(self) -> dict[str, Any]:
        cfg = load_config()
        return load_effective_expression_spec(cfg, force_sync=False)

    def sync_from_excel(self) -> dict[str, Any]:
        cfg = load_config()
        try:
            return load_effective_expression_spec(cfg, force_sync=True)
        except FileNotFoundError as exc:
            raise NotFoundError("意图表达维度推导 Excel", str(exc)) from exc

    def update_params(self, body: Any) -> dict[str, Any]:
        ov_path = self._override_path()
        ov = read_expression_override(ov_path)

        for k, v in (body.state_weight_overrides or {}).items():
            if float(v) < 0:
                raise ValidationAppError(f"先验权重不能为负数：{k}={v}")
            ov["state_weight_overrides"][str(k)] = round(float(v), 6)

        for k, v in (body.forbidden_rule_overrides or {}).items():
            ov["forbidden_rule_overrides"][str(k)] = bool(v)

        for k, v in (body.synergy_multiplier_overrides or {}).items():
            if float(v) <= 0:
                raise ValidationAppError(f"联动倍率必须大于 0：{k}={v}")
            ov["synergy_multiplier_overrides"][str(k)] = round(float(v), 4)

        if body.base_sample_total is not None:
            ov["base_sample_total"] = int(body.base_sample_total)
        if body.high_freq_threshold is not None:
            ov["high_freq_threshold"] = round(float(body.high_freq_threshold), 4)

        _atomic_write_json(ov_path, ov)
        logger.info("Updated expression_spec_override params at %s", ov_path)
        return self.get_effective_spec()

    def update_factor_status(self, body: Any) -> dict[str, Any]:
        spec = self.get_effective_spec()
        known_ids = {f["id"] for f in (spec.get("factors") or [])}
        fid = body.factor_id.strip()
        if fid not in known_ids:
            raise NotFoundError("表达因子编码", fid)

        ov_path = self._override_path()
        ov = read_expression_override(ov_path)
        ov["factor_status_overrides"][fid] = body.source_status
        _atomic_write_json(ov_path, ov)
        logger.info("Updated factor %s status -> %s", fid, body.source_status)
        return self.get_effective_spec()

    def create_factor(self, body: Any) -> dict[str, Any]:
        slot = body.formula_slot.strip()
        if slot not in SLOT_PREFIX_MAP:
            raise ValidationAppError(f"未知表达公式槽位：{slot}")

        spec = self.get_effective_spec()
        new_id = allocate_next_factor_id(spec.get("factors") or [], slot)
        entry = {
            "id": new_id,
            "source_status": body.source_status,
            "formula_slot": slot,
            "subcategory": body.subcategory.strip(),
            "label": body.label.strip(),
            "decision_basis": body.decision_basis,
            "linked_axes": body.linked_axes.strip(),
            "example": body.example.strip(),
            "is_custom": True,
        }

        ov_path = self._override_path()
        ov = read_expression_override(ov_path)
        ov["custom_factors"].append(entry)
        _atomic_write_json(ov_path, ov)
        logger.info("Created custom distilled factor %s (%s)", new_id, entry["label"])
        return {"created_factor": entry, "spec": self.get_effective_spec()}

    def preview_sampling(self, body: Any) -> dict[str, Any]:
        spec = self.get_effective_spec()
        plan = sample_expression_plan(
            spec,
            total_samples=body.total_samples,
            seed=body.seed,
            include_pending=body.include_pending,
        )
        return {
            "target_total": plan["target_total"],
            "actual_total": plan["actual_total"],
            "valid_combos_covered": plan["valid_combos_covered"],
            "expression_factors_covered": plan["expression_factors_covered"],
            "expression_factors_total": plan["expression_factors_total"],
            "coverage_ratio": plan["coverage_ratio"],
            "sample_cards": plan["cards"][:24],
        }
