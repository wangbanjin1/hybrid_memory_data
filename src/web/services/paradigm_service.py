"""Paradigm, dimension/mode override, and scenario registry management service."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.pipeline.config import load_config
from src.pipeline.exporter import _atomic_write_json
from src.pipeline.registry_sync import load_effective_registry
from src.web.errors import ConflictError, NotFoundError, ValidationAppError
from src.web.schemas import (
    DimensionUpsertRequest,
    InteractionModeUpsertRequest,
    ParadigmCreateRequest,
    ParadigmUpdateRequest,
    ScenarioRegistryUpsertRequest,
)
from src.web.services.expression_spec_service import ExpressionSpecService
from src.web.settings import WebSettings

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_slug(val: str, label: str) -> str:
    s = val.strip()
    if not re.fullmatch(r"[a-zA-Z0-9_\-\.]+", s):
        raise ValidationAppError(f"{label} 仅允许字母、数字、下划线、连字符或点号：{val}")
    return s


class ParadigmService:
    """Discovers, serves, upgrades Paradigm Packs and edits effective dimensions/modes/scenarios."""

    def __init__(self, settings: WebSettings) -> None:
        self.settings = settings
        self.expression_spec = ExpressionSpecService(settings.repo_root)

    def _iter_paradigm_files(self) -> list[Path]:
        if not self.settings.paradigms_dir.exists():
            return []
        return sorted(self.settings.paradigms_dir.glob("*/paradigm.json"))

    def _override_path(self) -> Path:
        return self.settings.repo_root / "configs" / "dimensions_override.json"

    def _default_cfg_path(self) -> Path:
        return self.settings.repo_root / "configs" / "default.json"

    def _read_override(self) -> dict[str, Any]:
        p = self._override_path()
        if not p.exists():
            return {
                "description": "Local dimension & mode overlay",
                "dimension_overrides": {},
                "custom_dimensions": [],
                "disabled_dimensions": [],
                "mode_overrides": {},
                "custom_modes": [],
                "custom_ood_classes": [],
            }
        data = json.loads(p.read_text(encoding="utf-8"))
        data.setdefault("dimension_overrides", {})
        data.setdefault("custom_dimensions", [])
        data.setdefault("disabled_dimensions", [])
        data.setdefault("mode_overrides", {})
        data.setdefault("custom_modes", [])
        return data

    def get_effective_registry(self) -> dict[str, Any]:
        cfg = load_config()
        cfg["registry"]["auto_sync_from_excel"] = False
        return load_effective_registry(cfg, force_sync=False)

    def list_paradigms(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for pfile in self._iter_paradigm_files():
            try:
                raw = json.loads(pfile.read_text(encoding="utf-8"))
                items.append({
                    "paradigm_id": raw["paradigm_id"],
                    "name": raw["name"],
                    "version": raw.get("version", "1.0"),
                    "status": raw.get("status", "active"),
                    "owner": raw.get("owner", ""),
                    "summary": raw.get("summary", ""),
                    "preset_count": len(raw.get("presets") or []),
                    "presets": raw.get("presets") or [],
                })
            except Exception as exc:
                logger.warning("Failed to parse paradigm file %s: %s", pfile, exc)
        return items

    def get_paradigm_detail(self, paradigm_id: str) -> dict[str, Any]:
        pid = _safe_slug(paradigm_id, "范式标识")
        pfile = self.settings.paradigms_dir / pid / "paradigm.json"
        if not pfile.exists():
            raise NotFoundError("评测范式", pid)
        raw = json.loads(pfile.read_text(encoding="utf-8"))
        cfg = load_config()
        registry = self.get_effective_registry()

        presets_detail: list[dict[str, Any]] = []
        for pr in raw.get("presets") or []:
            pr_path = self.settings.repo_root / pr["path"]
            pr_cfg = json.loads(pr_path.read_text(encoding="utf-8")) if pr_path.exists() else {}
            presets_detail.append({**pr, "overrides": pr_cfg})

        return {
            **raw,
            "version_history": raw.get("version_history") or [],
            "presets": presets_detail,
            "business_rules": cfg.get("business_rules") or {},
            "capability_registry": cfg.get("capability_registry") or {},
            "default_ratios": cfg.get("ratios") or {},
            "default_qc": cfg.get("qc") or {},
            "dimensions_registry": registry,
        }

    def update_paradigm(self, paradigm_id: str, body: ParadigmUpdateRequest) -> dict[str, Any]:
        pid = _safe_slug(paradigm_id, "范式标识")
        pfile = self.settings.paradigms_dir / pid / "paradigm.json"
        if not pfile.exists():
            raise NotFoundError("评测范式", pid)
        raw = json.loads(pfile.read_text(encoding="utf-8"))
        history = list(raw.get("version_history") or [])
        history.insert(0, {
            "from_version": raw.get("version", "1.0"),
            "to_version": body.version,
            "note": body.upgrade_note or "更新范式定义",
            "updated_at": _utc_now(),
        })
        raw["name"] = body.name
        raw["version"] = body.version
        raw["status"] = body.status
        raw["owner"] = body.owner
        raw["summary"] = body.summary
        if body.five_stage_contract:
            raw["five_stage_contract"] = body.five_stage_contract
        if body.onboarding_checklist:
            raw["onboarding_checklist"] = body.onboarding_checklist
        raw["version_history"] = history[:30]
        _atomic_write_json(pfile, raw)
        logger.info("Updated paradigm %s -> v%s", pid, body.version)
        return self.get_paradigm_detail(pid)

    def create_paradigm(self, body: ParadigmCreateRequest) -> dict[str, Any]:
        pid = _safe_slug(body.paradigm_id, "范式标识")
        pdir = self.settings.paradigms_dir / pid
        pfile = pdir / "paradigm.json"
        if pfile.exists():
            raise ConflictError(f"范式 {pid} 已存在")
        base_file = self.settings.paradigms_dir / _safe_slug(body.clone_from, "模板范式") / "paradigm.json"
        if base_file.exists():
            raw = json.loads(base_file.read_text(encoding="utf-8"))
        else:
            raw = {
                "config_path": "configs/default.json",
                "registry_path": "configs/dimensions_registry.json",
                "presets": [],
                "five_stage_contract": [],
                "onboarding_checklist": [],
            }
        raw["paradigm_id"] = pid
        raw["name"] = body.name
        raw["version"] = body.version
        raw["status"] = "draft"
        raw["owner"] = body.owner
        raw["summary"] = body.summary
        raw["version_history"] = [{
            "from_version": "-",
            "to_version": body.version,
            "note": f"基于 {body.clone_from} 克隆创建新场景范式",
            "updated_at": _utc_now(),
        }]
        _atomic_write_json(pfile, raw)
        logger.info("Created new paradigm %s (v%s)", pid, body.version)
        return self.get_paradigm_detail(pid)

    def upsert_dimension(self, body: DimensionUpsertRequest) -> dict[str, Any]:
        code = _safe_slug(body.code, "维度编码")
        ov = self._read_override()
        base_reg_path = self.settings.repo_root / "configs" / "dimensions_registry.json"
        base_reg = json.loads(base_reg_path.read_text(encoding="utf-8"))
        base_codes = {d["code"] for d in (base_reg.get("minimal_dimensions") or [])}

        payload = {
            "code": code,
            "module": body.module,
            "name": body.name,
            "scenarios": body.scenarios,
            "metrics": body.metrics,
            "quota_weight": body.quota_weight,
            "enabled": body.enabled,
            "interaction_modes_pos": body.interaction_modes_pos,
            "interaction_modes_neg": body.interaction_modes_neg,
        }

        disabled = set(ov.get("disabled_dimensions") or [])
        if body.enabled:
            disabled.discard(code)
        else:
            disabled.add(code)
        ov["disabled_dimensions"] = sorted(disabled)

        if code in base_codes:
            ov["dimension_overrides"][code] = payload
        else:
            customs = [c for c in ov["custom_dimensions"] if c.get("code") != code]
            customs.append({
                **payload,
                "evaluatable_in_stage_b": True,
                "default_requires_memory": True,
                "positive_primitive": "generic_positive",
                "negative_primitive": "generic_negative",
                "pos_complexity": "small_model",
                "neg_complexity": "large_model",
            })
            ov["custom_dimensions"] = customs

        _atomic_write_json(self._override_path(), ov)
        logger.info("Upserted evaluation dimension %s (enabled=%s)", code, body.enabled)
        return self.get_effective_registry()

    def delete_custom_dimension(self, code: str) -> dict[str, Any]:
        cleaned = _safe_slug(code, "维度编码")
        ov = self._read_override()
        before = len(ov["custom_dimensions"])
        ov["custom_dimensions"] = [c for c in ov["custom_dimensions"] if c.get("code") != cleaned]
        ov["dimension_overrides"].pop(cleaned, None)
        if cleaned in ov["disabled_dimensions"]:
            ov["disabled_dimensions"] = [x for x in ov["disabled_dimensions"] if x != cleaned]
        if len(ov["custom_dimensions"]) == before and cleaned not in ov.get("dimension_overrides", {}):
            # If it's a built-in dimension, restore its default by removing overrides/disabled
            pass
        _atomic_write_json(self._override_path(), ov)
        return self.get_effective_registry()

    def upsert_interaction_mode(self, body: InteractionModeUpsertRequest) -> dict[str, Any]:
        code = _safe_slug(body.code, "交互模式编码")
        ov = self._read_override()
        base_reg = json.loads((self.settings.repo_root / "configs" / "dimensions_registry.json").read_text(encoding="utf-8"))
        base_codes = {m["code"] for m in (base_reg.get("interaction_modes") or [])}
        entry = {
            "code": code,
            "turn_group": body.turn_group,
            "name": body.name,
            "transaction": body.transaction,
            "flow": body.flow,
            "eval_role": body.eval_role,
            "simulator_rule": body.simulator_rule,
        }
        if code in base_codes:
            ov["mode_overrides"][code] = entry
        else:
            customs = [m for m in ov["custom_modes"] if m.get("code") != code]
            customs.append(entry)
            ov["custom_modes"] = customs
        _atomic_write_json(self._override_path(), ov)
        logger.info("Upserted interaction mode %s", code)
        return self.get_effective_registry()

    def upsert_scenario_capability(self, body: ScenarioRegistryUpsertRequest) -> dict[str, Any]:
        dom_id = _safe_slug(body.domain_id, "场景标识")
        cap_id = _safe_slug(body.capability_id, "能力标识")
        cfg_path = self._default_cfg_path()
        raw_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cap_reg = raw_cfg.setdefault("capability_registry", {"schema_version": "1.0", "domains": {}})
        domains = cap_reg.setdefault("domains", {})
        existing = domains.get(dom_id) or {"capabilities": {}}
        existing["cn"] = body.cn
        existing["status"] = body.status
        caps = existing.setdefault("capabilities", {})
        caps[cap_id] = {
            "cn": body.capability_cn,
            "supported_modes": body.supported_modes or ["single"],
        }
        domains[dom_id] = existing
        _atomic_write_json(cfg_path, raw_cfg)
        logger.info("Upserted scenario capability %s / %s", dom_id, cap_id)
        return cap_reg

    # ---- Editable QA Rules (configs/qa_rules.json) ----
    def _qa_rules_path(self) -> Path:
        return self.settings.repo_root / "configs" / "qa_rules.json"

    def get_qa_rules(self) -> dict[str, Any]:
        p = self._qa_rules_path()
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
        return {"schema_version": "1.0", "description": "", "rules": []}

    def upsert_qa_rule(self, body: Any) -> dict[str, Any]:
        rid = _safe_slug(body.rule_id, "质检规则ID")
        data = self.get_qa_rules()
        rules = list(data.get("rules") or [])
        entry = {
            "rule_id": rid,
            "name": body.name.strip(),
            "severity": body.severity,
            "enabled": bool(body.enabled),
            "check_type": body.check_type.strip(),
            "params": dict(body.params or {}),
            "description": body.description.strip(),
        }
        replaced = False
        for i, r in enumerate(rules):
            if r.get("rule_id") == rid:
                rules[i] = entry
                replaced = True
                break
        if not replaced:
            rules.append(entry)
        data["rules"] = rules
        _atomic_write_json(self._qa_rules_path(), data)
        logger.info("Upserted QA rule %s (severity=%s, enabled=%s)", rid, entry["severity"], entry["enabled"])
        return data

    def delete_qa_rule(self, rule_id: str) -> dict[str, Any]:
        rid = _safe_slug(rule_id, "质检规则ID")
        data = self.get_qa_rules()
        rules = [r for r in (data.get("rules") or []) if r.get("rule_id") != rid]
        data["rules"] = rules
        _atomic_write_json(self._qa_rules_path(), data)
        logger.info("Deleted QA rule %s", rid)
        return data

    # ---- Extensible Persona / Tag / Expression Catalog (configs/persona_catalog.json) ----
    def _persona_catalog_path(self) -> Path:
        return self.settings.repo_root / "configs" / "persona_catalog.json"

    def get_persona_catalog(self) -> dict[str, Any]:
        p = self._persona_catalog_path()
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
        return {"schema_version": "1.0", "archetypes": [], "behavior_tags": [], "personalized_expression_pool": []}

    def upsert_persona_archetype(self, body: Any) -> dict[str, Any]:
        item_id = _safe_slug(body.id, "职业原型ID")
        cat = self.get_persona_catalog()
        items = list(cat.get("archetypes") or [])
        entry = {
            "id": item_id,
            "archetype": body.archetype.strip(),
            "enabled": bool(body.enabled),
            "primary_apps": [x.strip() for x in body.primary_apps if x.strip()],
            "venues": [x.strip() for x in body.venues if x.strip()],
            "style": body.style.strip(),
            "habits": [x.strip() for x in body.habits if x.strip()],
            "forbidden": [x.strip() for x in body.forbidden if x.strip()],
            "aliases": {str(k).strip(): str(v).strip() for k, v in (body.aliases or {}).items() if str(k).strip() and str(v).strip()},
            "match_hints": body.match_hints.strip(),
        }
        replaced = False
        for i, it in enumerate(items):
            if it.get("id") == item_id:
                items[i] = entry
                replaced = True
                break
        if not replaced:
            items.append(entry)
        cat["archetypes"] = items
        _atomic_write_json(self._persona_catalog_path(), cat)
        logger.info("Upserted persona archetype %s (%s)", item_id, entry["archetype"])
        return cat

    def delete_persona_archetype(self, item_id: str) -> dict[str, Any]:
        iid = _safe_slug(item_id, "职业原型ID")
        cat = self.get_persona_catalog()
        cat["archetypes"] = [it for it in (cat.get("archetypes") or []) if it.get("id") != iid]
        _atomic_write_json(self._persona_catalog_path(), cat)
        return cat

    def upsert_persona_tag(self, body: Any) -> dict[str, Any]:
        item_id = _safe_slug(body.id, "行为标签ID")
        cat = self.get_persona_catalog()
        items = list(cat.get("behavior_tags") or [])
        entry = {
            "id": item_id,
            "name": body.name.strip(),
            "category": body.category.strip(),
            "enabled": bool(body.enabled),
            "trigger_hint": body.trigger_hint.strip(),
            "prompt_effect": body.prompt_effect.strip(),
        }
        replaced = False
        for i, it in enumerate(items):
            if it.get("id") == item_id:
                items[i] = entry
                replaced = True
                break
        if not replaced:
            items.append(entry)
        cat["behavior_tags"] = items
        _atomic_write_json(self._persona_catalog_path(), cat)
        logger.info("Upserted persona behavior tag %s (%s)", item_id, entry["name"])
        return cat

    def delete_persona_tag(self, item_id: str) -> dict[str, Any]:
        iid = _safe_slug(item_id, "行为标签ID")
        cat = self.get_persona_catalog()
        cat["behavior_tags"] = [it for it in (cat.get("behavior_tags") or []) if it.get("id") != iid]
        _atomic_write_json(self._persona_catalog_path(), cat)
        return cat

    def upsert_persona_expression(self, body: Any) -> dict[str, Any]:
        item_id = _safe_slug(body.id, "个性化表达组ID")
        cat = self.get_persona_catalog()
        items = list(cat.get("personalized_expression_pool") or [])
        entry = {
            "id": item_id,
            "target_type": body.target_type,
            "target_id": body.target_id.strip(),
            "target_cn": body.target_cn.strip(),
            "enabled": bool(body.enabled),
            "expressions": [x.strip() for x in body.expressions if x.strip()],
        }
        replaced = False
        for i, it in enumerate(items):
            if it.get("id") == item_id:
                items[i] = entry
                replaced = True
                break
        if not replaced:
            items.append(entry)
        cat["personalized_expression_pool"] = items
        _atomic_write_json(self._persona_catalog_path(), cat)
        logger.info("Upserted persona expression group %s", item_id)
        return cat

    def delete_persona_expression(self, item_id: str) -> dict[str, Any]:
        iid = _safe_slug(item_id, "个性化表达组ID")
        cat = self.get_persona_catalog()
        cat["personalized_expression_pool"] = [it for it in (cat.get("personalized_expression_pool") or []) if it.get("id") != iid]
        _atomic_write_json(self._persona_catalog_path(), cat)
        return cat
