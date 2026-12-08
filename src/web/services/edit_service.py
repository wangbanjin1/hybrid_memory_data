"""Dual-view safe online editing & rollback service for Stage B cases and Stage A dialogues."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any

from src.pipeline.capability_plan import build_capability_plan_from_gold
from src.pipeline.exporter import (
    _atomic_write_jsonl,
    build_clean_agent_input_record,
    build_unidirectional_eval_stream,
)
from src.pipeline.qa_auditor import audit_stage_a_carrier_cooperation, audit_stage_b_case
from src.pipeline.qa_workbench_builder import detect_qa_flags
from src.pipeline.qc_gate import verify_exported_dual_view_isolation
from src.pipeline.rule_engine import BusinessRuleEngine
from src.web.db import AppDatabase
from src.web.errors import NotFoundError, ValidationAppError
from src.web.schemas import StageADialogueEditRequest, StageBCaseEditRequest
from src.web.services.run_service import SPLITS, RunService

logger = logging.getLogger(__name__)


def _rebuild_gold_3gpp(
    gold_intent: dict[str, Any] | None,
    eng: BusinessRuleEngine,
    *,
    case_id: str = "MANUAL_EDIT",
    persona_id: str = "USER_000",
    input_modality: str = "natural_language",
) -> Any:
    if not isinstance(gold_intent, dict):
        return None
    alloc = "CN_dynamic" if input_modality == "natural_language" else "UE_local"
    inc_opt = bool(gold_intent.get("optional_kqi_included", True))
    if isinstance(gold_intent.get("multi_intents"), list) and gold_intent["multi_intents"]:
        out = []
        for idx, sub in enumerate(gold_intent["multi_intents"]):
            app_id = sub.get("app") or ""
            sub_svc = sub.get("sub_service") or ""
            out.append(
                eng.build_3gpp_intent_option2(
                    intent_id=f"{case_id}_M{idx + 1}",
                    issuer_id=persona_id,
                    app_id=app_id,
                    sub_service=sub_svc,
                    start_time=str(sub.get("start_time") or gold_intent.get("start_time") or "19:00"),
                    end_time=str(sub.get("end_time") or gold_intent.get("end_time") or "20:00"),
                    duration_min=int(sub.get("duration_min") if sub.get("duration_min") is not None else gold_intent.get("duration_min") or 60),
                    kqi=sub.get("kqi") or {},
                    allocation_mode=alloc,
                    target_date=sub.get("target_date") or gold_intent.get("target_date"),
                    include_optional=inc_opt,
                )
            )
        return out
    return eng.build_3gpp_intent_option2(
        intent_id=case_id,
        issuer_id=persona_id,
        app_id=str(gold_intent.get("app") or ""),
        sub_service=str(gold_intent.get("sub_service") or ""),
        start_time=str(gold_intent.get("start_time") or "19:00"),
        end_time=str(gold_intent.get("end_time") or "20:00"),
        duration_min=int(gold_intent.get("duration_min") or 60),
        kqi=gold_intent.get("kqi") or {},
        allocation_mode=alloc,
        target_date=gold_intent.get("target_date"),
        include_optional=inc_opt,
    )


class EditService:
    """Applies validated edits atomically to both eval_ground_truth and agent_inputs with rollback."""

    def __init__(self, run_service: RunService, db: AppDatabase) -> None:
        self.run_service = run_service
        self.db = db

    def _find_partition_rows(self, run_dir: Path, predicate) -> tuple[str, list[dict[str, Any]], int]:
        for sp in SPLITS:
            gt_path = run_dir / "eval_ground_truth" / f"{sp}.jsonl"
            if not gt_path.exists():
                continue
            rows = [json.loads(line) for line in gt_path.read_text(encoding="utf-8").splitlines() if line.strip()]
            for idx, row in enumerate(rows):
                if predicate(row):
                    return sp, rows, idx
        raise NotFoundError("目标样本")

    def _write_dual_view_partition(self, run_dir: Path, split: str, gt_rows: list[dict[str, Any]]) -> None:
        for row in gt_rows:
            row["evaluation_stream"] = build_unidirectional_eval_stream(row, agent_view=False)
        ai_rows = [build_clean_agent_input_record(row) for row in gt_rows]
        _atomic_write_jsonl(run_dir / "eval_ground_truth" / f"{split}.jsonl", gt_rows)
        _atomic_write_jsonl(run_dir / "agent_inputs" / f"{split}.jsonl", ai_rows)
        leak_errs = verify_exported_dual_view_isolation(run_dir)
        if leak_errs:
            raise ValidationAppError(f"双视角防泄露校验失败：{leak_errs[:3]}")

    def edit_stage_b_case(self, run_id: str, case_id: str, req: StageBCaseEditRequest) -> dict[str, Any]:
        loaded = self.run_service._load_run(run_id)
        split, gt_rows, u_idx = self._find_partition_rows(
            loaded.run_dir,
            lambda r: any(c.get("case_id") == case_id for c in (r.get("stage_b_eval_cases") or [])),
        )
        sample = gt_rows[u_idx]
        c_idx = next(i for i, c in enumerate(sample["stage_b_eval_cases"]) if c["case_id"] == case_id)
        before_case = copy.deepcopy(sample["stage_b_eval_cases"][c_idx])
        updated_case = copy.deepcopy(before_case)

        biz_rules = loaded.cfg.get("business_rules") or self.run_service._default_cfg["business_rules"]
        cap_reg = loaded.cfg.get("capability_registry") or self.run_service._default_cfg.get("capability_registry")
        eng = BusinessRuleEngine(biz_rules)

        if req.user_turn1 is not None:
            updated_case["user_turn1"] = req.user_turn1
        if req.user_turn1_structured_opt1 is not None:
            if not isinstance(req.user_turn1_structured_opt1, dict) or len(req.user_turn1_structured_opt1) != 8:
                raise ValidationAppError("3GPP 半结构化输入必须为精确 8 键对象")
            updated_case["user_turn1_structured_opt1"] = req.user_turn1_structured_opt1
            updated_case["user_turn1"] = json.dumps(req.user_turn1_structured_opt1, ensure_ascii=False)
        if req.clear_gold_intent:
            updated_case["gold_intent_template"] = None
            updated_case["gold_3gpp_intent"] = None
            updated_case["capability_plan"] = None
        elif req.gold_intent_template is not None:
            updated_case["gold_intent_template"] = req.gold_intent_template
            updated_case["gold_3gpp_intent"] = _rebuild_gold_3gpp(
                req.gold_intent_template,
                eng,
                case_id=case_id,
                persona_id=sample["persona_id"],
                input_modality=str(updated_case.get("input_modality") or "natural_language"),
            )
            updated_case["capability_plan"] = build_capability_plan_from_gold(req.gold_intent_template)
        if req.clear_user_simulator:
            updated_case["user_simulator_spec"] = None
        elif req.user_simulator_spec is not None:
            updated_case["user_simulator_spec"] = req.user_simulator_spec

        flags = detect_qa_flags(updated_case, sample)
        audit = audit_stage_b_case(updated_case, sample, eng, cap_reg, flags)
        if req.dry_validate_only:
            return {"dry_validate_only": True, "case": updated_case, "audit": audit}

        sample["stage_b_eval_cases"][c_idx] = updated_case
        self._write_dual_view_partition(loaded.run_dir, split, gt_rows)
        edit_rec = self.db.record_edit(
            run_id=run_id,
            target_type="stage_b_case",
            persona_id=sample["persona_id"],
            target_id=case_id,
            editor=req.editor,
            reason=req.reason,
            before_obj=before_case,
            after_obj=updated_case,
        )
        self.run_service.invalidate(run_id)
        logger.info("Edited Stage B case %s/%s by %s (edit_id=%d)", run_id, case_id, req.editor or "anonymous", edit_rec["edit_id"])
        return {"dry_validate_only": False, "edit_id": edit_rec["edit_id"], "case": updated_case, "audit": audit}

    def edit_stage_a_dialogue(
        self,
        run_id: str,
        persona_id: str,
        node_id: str,
        req: StageADialogueEditRequest,
    ) -> dict[str, Any]:
        loaded = self.run_service._load_run(run_id)
        split, gt_rows, u_idx = self._find_partition_rows(loaded.run_dir, lambda r: r.get("persona_id") == persona_id)
        sample = gt_rows[u_idx]
        ev_idx = next((i for i, e in enumerate(sample["stage_a_events"]) if e["node_id"] == node_id), None)
        if ev_idx is None:
            raise NotFoundError("Stage A 节点", f"{persona_id}/{node_id}")
        ev = sample["stage_a_events"][ev_idx]
        if ev.get("carrier") != "dialogue":
            raise ValidationAppError("仅支持编辑 Stage A 对话事件，结构化网元单据保持只读以防破坏状态机")
        if not req.dialogue_turns:
            raise ValidationAppError("dialogue_turns 不能为空")

        before_ev = copy.deepcopy(ev)
        updated_ev = copy.deepcopy(ev)
        updated_ev["dialogue_turns"] = req.dialogue_turns
        sample["stage_a_events"][ev_idx] = updated_ev

        self._write_dual_view_partition(loaded.run_dir, split, gt_rows)
        edit_rec = self.db.record_edit(
            run_id=run_id,
            target_type="stage_a_dialogue",
            persona_id=persona_id,
            target_id=node_id,
            editor=req.editor,
            reason=req.reason,
            before_obj=before_ev,
            after_obj=updated_ev,
        )
        self.run_service.invalidate(run_id)
        biz_rules = loaded.cfg.get("business_rules") or self.run_service._default_cfg["business_rules"]
        coop = audit_stage_a_carrier_cooperation(sample, BusinessRuleEngine(biz_rules))
        row = next((r for r in coop if r["node_id"] == node_id), None)
        return {"edit_id": edit_rec["edit_id"], "event": updated_ev, "coop_row": row}

    def rollback_edit(self, run_id: str, edit_id: int, editor: str, reason: str) -> dict[str, Any]:
        rec = self.db.get_edit_by_id(edit_id)
        if rec is None or rec["run_id"] != run_id:
            raise NotFoundError("修订记录", str(edit_id))
        loaded = self.run_service._load_run(run_id)
        persona_id = rec["persona_id"]
        target_id = rec["target_id"]
        target_type = rec["target_type"]
        split, gt_rows, u_idx = self._find_partition_rows(loaded.run_dir, lambda r: r.get("persona_id") == persona_id)
        sample = gt_rows[u_idx]

        if target_type == "stage_b_case":
            c_idx = next((i for i, c in enumerate(sample["stage_b_eval_cases"]) if c["case_id"] == target_id), None)
            if c_idx is None:
                raise NotFoundError("Stage B 题目", target_id)
            cur_obj = copy.deepcopy(sample["stage_b_eval_cases"][c_idx])
            sample["stage_b_eval_cases"][c_idx] = copy.deepcopy(rec["before"])
        elif target_type == "stage_a_dialogue":
            e_idx = next((i for i, e in enumerate(sample["stage_a_events"]) if e["node_id"] == target_id), None)
            if e_idx is None:
                raise NotFoundError("Stage A 节点", target_id)
            cur_obj = copy.deepcopy(sample["stage_a_events"][e_idx])
            sample["stage_a_events"][e_idx] = copy.deepcopy(rec["before"])
        else:
            raise ValidationAppError(f"不支持回滚的目标类型：{target_type}")

        self._write_dual_view_partition(loaded.run_dir, split, gt_rows)
        new_rec = self.db.record_edit(
            run_id=run_id,
            target_type=target_type,
            persona_id=persona_id,
            target_id=target_id,
            editor=editor,
            reason=f"[回滚 #{edit_id}] {reason}",
            before_obj=cur_obj,
            after_obj=rec["before"],
        )
        self.run_service.invalidate(run_id)
        return {"rolled_back_edit_id": edit_id, "new_edit_id": new_rec["edit_id"], "target_id": target_id}
