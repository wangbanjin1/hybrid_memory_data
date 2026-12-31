"""Three-gate automated QC for the rolling evaluation dataset pipeline.

Gate 1 (Always-on deterministic hard checks):
  - Valid ISO timestamps & chronological order, strict carrier/payload/location isolation
  - 3GPP Option-1 8-field JSON validation & clean text validation
  - Normalized (NFKC + casefold + whitespace-agnostic) anti-leakage check against forbidden_tokens
  - Multi-memory combo compatibility & recall-count consistency

Gate 2 (``use_llm`` heterogeneous judge_model semantic audit):
  - Audits rendered Stage B queries with ``judge_model != generator_model``
  - Strictly requires ``resp.get("passed") is True`` and blocks batch commit on failures

Gate 3 (``use_llm`` embedding deduplication via ``text-embedding-v4``):
  - Verifies vector count/finiteness and blocks batch commit when near-duplicates exceed threshold
"""

from __future__ import annotations

import json
import logging
import math
import re
import unicodedata
from datetime import datetime
from typing import Any

from src.pipeline.expression_render import expression_errors
from src.pipeline.eval_direction import case_errors, instruction as direction_instruction, pin_form
from src.pipeline.rolling_procedures import validate_procedure
from src.pipeline.evidence_consistency import audit_case
from src.pipeline.habit_evidence import HABIT, audit_habit
from src.pipeline.llm_client import DashScopeClient, cosine_similarity
from src.pipeline.llm_generator import (
    _validate_probe_output,
    check_clean_text,
    check_relative_date_consistency,
)
from src.pipeline.material_pool import validate_3gpp_opt1_payload
from src.pipeline.rolling_task_planner import are_tasks_compatible

logger = logging.getLogger(__name__)

_ROLLING_JUDGE_SYSTEM = (
    "你是严谨的评测集质量审计员。给定一条用户评测请求文本（user_turn1）、目标任务标题（task_title）、"
    "本轮发言要求（expression_guidance）、核对规则（check_rule）、预期动作（expected_action）"
    "与禁止提前泄露的参数词（forbidden_tokens），请以 expression_guidance 与 expected_action 为准，"
    "同时核实本轮意图表达计划中的表达要求是否在实际文本中体现。判断该请求是否自然合理、贴合本轮考察要求且未泄露禁止词（注意：历史防误写类反例任务如纯咨询不写入、"
    "偶发防误提炼等，其本轮请求本来就是正常发起保障以检验模型是否误用历史，不应误判为必须是纯咨询）。"
    '严格返回 JSON 对象：{"passed": true或false, "reason": "不超过40字的客观判定理由"}。'
)

_WS_RE = re.compile(r"\s+")


def _norm_text(text: str) -> str:
    return _WS_RE.sub("", unicodedata.normalize("NFKC", text)).casefold()


def find_leaked_tokens(text: str, forbidden_tokens: list[str] | tuple[str, ...]) -> list[str]:
    """Find forbidden tokens in ``text`` after NFKC + casefold + whitespace normalization."""
    norm_u = _norm_text(text)
    leaked: list[str] = []
    for tok in forbidden_tokens:
        if not tok:
            continue
        if _norm_text(tok) in norm_u:
            leaked.append(tok)
    return leaked


def run_gate1_deterministic(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Run strict deterministic structural, isolation, 3GPP-schema, and anti-leakage checks."""
    errors: list[str] = []
    consistency = []
    seen_record_ids: set[str] = set()
    for row in rows:
        uid = row.get("persona_id", "<unknown>")
        prev_dt: datetime | None = None
        valid_ev_ids: set[str] = set()
        for ev in row.get("stage_a_events", []):
            nid = ev.get("node_id", "<missing_node_id>")
            ts = str(ev.get("timestamp") or "").strip()
            if not ts:
                errors.append(f"STAGE_A_MISSING_TS:{uid}:{nid}")
            else:
                try:
                    cur_dt = datetime.fromisoformat(ts)
                    if prev_dt is not None and cur_dt < prev_dt:
                        errors.append(f"STAGE_A_NON_MONOTONIC:{uid}:{nid}")
                    prev_dt = cur_dt
                except ValueError:
                    errors.append(f"STAGE_A_INVALID_TS:{uid}:{nid}:{ts}")

            carrier = ev.get("carrier")
            if carrier == "ticket":
                tp = ev.get("ticket_payload")
                if not tp:
                    errors.append(f"TICKET_MISSING_PAYLOAD:{nid}")
                else:
                    rid = str(tp.get("record_id") or "").strip()
                    if not rid:
                        errors.append(f"TICKET_MISSING_RECORD_ID:{nid}")
                    elif rid in seen_record_ids:
                        errors.append(f"DUPLICATE_TICKET_RECORD_ID:{nid}:{rid}")
                    else:
                        seen_record_ids.add(rid)
                        if uid and uid != "<unknown>" and f"_{uid}_" not in rid:
                            errors.append(f"TICKET_RECORD_ID_NOT_SCOPED:{nid}:{rid}")
                if ev.get("dialogue_turns"):
                    errors.append(f"TICKET_HAS_DIALOGUE:{nid}")
                if ev.get("venue"):
                    errors.append(f"TICKET_LEAKS_VENUE:{nid}")
            elif carrier == "dialogue":
                if ev.get("ticket_payload"):
                    errors.append(f"DIALOGUE_HAS_TICKET:{nid}")
                if ev.get("cell_id"):
                    errors.append(f"DIALOGUE_LEAKS_CELL:{nid}")
                turns = ev.get("dialogue_turns") or []
                if not turns:
                    errors.append(f"DIALOGUE_EMPTY_TURNS:{nid}")
                else:
                    u_txt = str(turns[0].get("content") or "")
                    if ev.get("input_modality") == "semi_structured_3gpp_opt1":
                        if validate_3gpp_opt1_payload(u_txt):
                            errors.append(f"STAGE_A_3GPP_INVALID:{nid}")
                    elif check_clean_text(u_txt):
                        errors.append(f"STAGE_A_DIRTY_TEXT:{nid}")
            else:
                errors.append(f"STAGE_A_INVALID_CARRIER:{nid}:{carrier}")
            valid_ev_ids.add(nid)

        # Storyline declaration <-> realized Stage A event consistency check
        fpaths = list(row.get("factor_paths") or [])
        sa_events = list(row.get("stage_a_events") or [])
        if row.get("storyline_track") == "pure_intent" and (
            sa_events or row.get("multi_point_snapshots") or row.get("active_storyline_modules")
        ):
            errors.append(f"ZERO_HISTORY_RESIDUAL_STORYLINE:{uid}")
        if row.get("degraded_to_intent"):
            # Degraded pure-intent samples must have no history or memory requirements
            if sa_events:
                errors.append(f"DEGRADED_INTENT_HAS_RESIDUAL_HISTORY:{uid}")
            for case in row.get("stage_b_eval_cases", []):
                if int((case.get("expected_gt") or {}).get("required_memory_count") or 0) > 0:
                    errors.append(f"DEGRADED_INTENT_REQUIRES_MEMORY:{uid}:{case.get('case_id')}")
        else:
            is_placeholder = row.get("is_placeholder") or any(
                k in p
                for p in fpaths
                for k in ("算网助端", "端网意图节能", "网内意图", "跨大场景多业务")
            )
            declares_hist = (not is_placeholder) and any(
                "故事线 / 时间轴 / 历史范围 / 已有" in p for p in fpaths
            )
            if fpaths and (sa_events or declares_hist):
                ev_roles = {str(e.get("event_role") or "") for e in sa_events}
                native_roles = {
                    "MOD_TTL_BRANCH": {"side_track", "stalling_trigger", "preference_change"},
                    "MOD_IMPLICIT_MIGRATION": {"preference_change"},
                    "MOD_CONFLICT_RESOLVE": {"preference_change"},
                    "MOD_SAME_DAY_PAIR": {"same_day_pair"},
                    "MOD_PROCEDURAL_LEARN": {"procedural_learn"},
                }
                for ev in sa_events:
                    ev_roles.update(native_roles.get(ev.get("module_id"), set()))
                has_noise_ev = any(
                    str(e.get("event_role") or "") == "noise_interference"
                    or bool((e.get("structured_label") or {}).get("is_noise"))
                    for e in sa_events
                )
                if (
                    any("故事线 / 历史事件与证据 / 干扰结构 / 有干扰" in p for p in fpaths)
                    and not has_noise_ev
                ):
                    errors.append(f"STAGE_A_STORYLINE_UNREALIZED:NOISE:{uid}")
                if (
                    any(
                        "偏好生命周期 / 已形成后演进" in p or "偏好变化方式 / 发生变化" in p
                        for p in fpaths
                    )
                    and "preference_change" not in ev_roles
                ):
                    errors.append(f"STAGE_A_STORYLINE_UNREALIZED:PREF_CHANGE:{uid}")
                if (
                    any("故事线 / 事件关系 / 主线与支线关系 / 存在支线" in p for p in fpaths)
                    and "side_track" not in ev_roles
                ):
                    errors.append(f"STAGE_A_STORYLINE_UNREALIZED:SIDE_TRACK:{uid}")
                if (
                    sa_events
                    and any("处理经验生命周期 / 已沉淀" in p for p in fpaths)
                    and "procedural_learn" not in ev_roles
                ):
                    errors.append(f"STAGE_A_STORYLINE_UNREALIZED:PROCEDURAL:{uid}")
                if (
                    sa_events
                    and any("意图表达 / 信息呈现 / 参照方式 / 同日" in p for p in fpaths)
                    and "same_day_pair" not in ev_roles
                ):
                    errors.append(f"STAGE_A_STORYLINE_UNREALIZED:SAME_DAY:{uid}")
                if (
                    sa_events
                    and any("实际运行结果 / 卡顿" in p for p in fpaths)
                    and "stalling_trigger" not in ev_roles
                ):
                    errors.append(f"STAGE_A_STORYLINE_UNREALIZED:STALLING:{uid}")

        snapshots = {
            s["checkpoint_label"]: s["timestamp"] for s in row.get("multi_point_snapshots", [])
        }
        cases = row.get("stage_b_eval_cases", [])
        f_paths = set(row.get("factor_paths") or [])
        plan_requires_memory = any(
            p.startswith("意图表达 / 信息呈现 / 记忆需求形态 / 需要记忆") for p in f_paths
        )
        has_history_bound_case = any(
            c.get("requires_memory")
            or (c.get("expected_gt") or {}).get("required_memory_count")
            or c.get("gold_evidence_node_ids")
            or str(c.get("task_id") or "").startswith(
                ("M1_", "M2_", "F1_", "F2_", "F3_", "E4_")
            )
            for c in cases
        )
        if sa_events and plan_requires_memory and not has_history_bound_case:
            errors.append(f"STAGE_A_UNUSED_HISTORY_NO_MEMORY_CASE:{uid}")
        for case in cases:
            errors.extend(f"{case['case_id']}:{err}" for err in validate_procedure(row, case))
            anchor = case.get("checkpoint_anchor", "StageA_End")
            if sa_events and "multi_point_snapshots" in row and anchor not in snapshots:
                errors.append(f"STAGE_B_UNKNOWN_CHECKPOINT:{case['case_id']}:{anchor}")
            evidence = set(case.get("gold_evidence_node_ids") or [])
            if evidence - valid_ev_ids:
                errors.append(f"STAGE_B_DANGLING_HISTORY_REF:{case['case_id']}")
            if anchor in snapshots and any(
                e["node_id"] in evidence and e["timestamp"] > snapshots[anchor] for e in sa_events
            ):
                errors.append(f"STAGE_B_FUTURE_EVIDENCE:{case['case_id']}")
            if case.get("requires_memory") and not evidence:
                errors.append(f"STAGE_B_MEMORY_REQUIRED_BUT_ZERO_EVIDENCE:{case['case_id']}")
            if not sa_events and (
                case.get("requires_memory") or case.get("gold_evidence_node_ids")
            ):
                errors.append(f"ZERO_HISTORY_MEMORY_DEPENDENCY:{case['case_id']}")
            if prev_dt and case.get("query_timestamp"):
                anchor_dt = (
                    datetime.fromisoformat(snapshots[anchor]) if anchor in snapshots else prev_dt
                )
                if datetime.fromisoformat(case["query_timestamp"]) <= anchor_dt:
                    errors.append(f"STAGE_A_AFTER_STAGE_B:{uid}:{case['case_id']}")

        for case in row.get("stage_b_eval_cases", []):
            cid = case.get("case_id", "<missing_case_id>")
            for tid in case.get("task_ids") or str(case.get("task_id") or "").split("+"):
                result = audit_case(row, case, tid)
                consistency.append({"case_id": cid, "task_id": tid, **result})
                for issue in result["冲突"]:
                    errors.append(f"EVIDENCE_CONFLICT:{cid}:{tid}:{issue}")
            if case.get("task_id") == HABIT:
                refs = case.get("gold_evidence_node_ids") or []
                if (not refs or len(set(refs)) != len(refs)
                        or case.get("prior_occurrence_count") != len(refs)):
                    errors.append(f"HABIT_HISTORY_COUNT:{cid}")
                try:
                    audit = audit_habit(row, case)
                except (TypeError, KeyError, ValueError, AttributeError):
                    errors.append(f"HABIT_EVIDENCE_MALFORMED:{cid}")
                else:
                    for issue in audit["检查提示"]:
                        if issue not in {"历史次数不符", "待复核运行质量"}:
                            errors.append(f"HABIT_EVIDENCE:{cid}:{issue}")
                    if audit["目标同组单据"] < audit["高频门槛"]:
                        errors.append(f"HABIT_BELOW_THRESHOLD:{cid}")
            u_txt = str(case.get("user_turn1") or "")
            if case.get("input_modality") == "semi_structured_3gpp_opt1":
                if validate_3gpp_opt1_payload(u_txt):
                    errors.append(f"STAGE_B_3GPP_INVALID:{cid}")
            elif check_clean_text(u_txt):
                errors.append(f"STAGE_B_DIRTY_TEXT:{cid}")

            gt = case.get("expected_gt")
            if not isinstance(gt, dict) or not gt:
                errors.append(f"STAGE_B_MISSING_GT:{cid}")
                continue
            if int(gt.get("required_memory_count") or 0) > 0 and not (
                gt.get("required_history_node_ids") or []
            ):
                errors.append(f"STAGE_B_MEMORY_REQUIRED_BUT_ZERO_EVIDENCE:{cid}")
            probe = case.get("probe_spec") or {}
            if probe:
                sim_rule = (case.get("user_simulator_spec") or {}).get("reply_rule", "")
                issues = _validate_probe_output(u_txt, sim_rule, case)
                if issues:
                    errors.append(f"STAGE_B_INVALID_PROBE:{cid}:{issues[0]}")
            tokens = [*gt.get("forbidden_tokens", []), *probe.get("forbidden_tokens", [])]
            for tok in find_leaked_tokens(u_txt, list(dict.fromkeys(tokens))):
                errors.append(f"STAGE_B_LEAK_TOKEN:{cid}:{tok}")
            gold = case.get("gold_intent_template") or gt.get("expected_slots") or {}
            exp_sub = str(gold.get("sub_service") or "")
            text = _norm_text(u_txt)
            opposite = {
                "开直播": ("看直播", "观看直播", "围观直播"),
                "看直播": ("开直播", "开播", "推流", "当主播"),
            }
            if any(word in text for word in opposite.get(exp_sub, ())):
                errors.append(f"STAGE_B_LIVE_SUB_CONFUSION:{cid}:{exp_sub}")
            action = str(gt.get("expected_action") or "")
            is_pure = (case.get("case_kind") or gt.get("case_kind")) == "pure_intent"
            if (
                is_pure
                and case.get("input_modality") != "semi_structured_3gpp_opt1"
                and (
                    action.startswith("extract_")
                    or action
                    in (
                        "negotiate_over_cap",
                        "clarify_before_execute",
                        "clarify_rule",
                        "revise_midturn",
                    )
                    or case.get("expected_interaction_mode") in ("I1.1", "I1.2")
                    or (not action and "SINGLE_EXACT" in str(case.get("task_id")))
                )
            ):
                intents = gold.get("multi_intents") or [gold]
                targets = [
                    (_norm_text(g.get("app_cn") or ""), _norm_text(g.get("sub_service") or ""))
                    for g in intents
                ]
                if not (
                    all(a and (a in text or (b and b in text)) for a, b in targets)
                    and re.search(
                        r"保障|同时保|保一|保住|稳住|稳一下|帮我保|要保|加速|优化|开通|流畅|不卡|别卡",
                        text,
                    )
                    and re.search(r"\d+:\d+|点|小时|分钟|今晚|今天|明天|现在|下午|上午|晚上|早上", text)
                ):
                    errors.append(f"STAGE_B_MINIMUM_INTENT:{cid}")
            for req_id in gt.get("required_history_node_ids") or []:
                if req_id not in valid_ev_ids:
                    errors.append(f"STAGE_B_DANGLING_HISTORY_REF:{cid}:{req_id}")
            if case.get("case_kind") == "multi_memory_combo":
                tids = case.get("task_ids") or []
                if len(tids) < 2 or not are_tasks_compatible(tids):
                    errors.append(f"COMBO_INCOMPATIBLE:{cid}:{tids}")
                if gt.get("required_memory_count") != len(tids):
                    errors.append(f"COMBO_COUNT_MISMATCH:{cid}")

    return {"passed": not errors, "error_count": len(errors), "errors": errors[:50],
            "evidence_consistency": consistency}


def run_gate2_semantic_audit(
    rows: list[dict[str, Any]],
    client: DashScopeClient,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Run heterogeneous judge_model semantic audit on rendered Stage B queries."""
    gen_model = str(cfg["llm"].get("generator_model") or "").strip()
    judge_model = str(cfg["llm"].get("judge_model") or "").strip()
    if not gen_model or not judge_model or judge_model == gen_model:
        raise ValueError(
            f"审计模型要求 judge_model != generator_model ({judge_model!r} vs {gen_model!r})"
        )

    total = 0
    passed = 0
    issues: list[dict[str, str]] = []
    for row in rows:
        for case in row.get("stage_b_eval_cases", []):
            total += 1
            gt = case.get("expected_gt") or {}
            payload = {
                "case_id": case["case_id"],
                "task_title": case.get("task_title", ""),
                "case_kind": case.get("case_kind", ""),
                "expected_action": gt.get("expected_action", ""),
                "意图表达": case.get("expression_plan"),
                "传输方向要求": case.get("direction_plan"),
                "expression_guidance": (case.get("probe_spec") or {}).get(
                    "expression_guidance", ""
                ),
                "check_rule": gt.get("check_rule", ""),
                "user_turn1": case.get("user_turn1", ""),
                "forbidden_tokens": gt.get("forbidden_tokens") or [],
            }
            resp = client.call_json_sync(
                model=judge_model,
                system=_ROLLING_JUDGE_SYSTEM,
                user=json.dumps(payload, ensure_ascii=False),
                max_tokens=160,
                temperature=0.1,
                tag=f"rolling_qc_judge:{case['case_id']}",
            )
            ok = isinstance(resp, dict) and resp.get("passed") is True
            if not ok and case.get("input_modality") != "semi_structured_3gpp_opt1":
                first_reason = (
                    str(resp.get("reason") or "judge_rejected")
                    if isinstance(resp, dict)
                    else "invalid_judge_payload"
                )
                repair_payload = {
                    "original": case.get("user_turn1", ""),
                    "task_title": case.get("task_title", ""),
                    "check_rule": gt.get("check_rule", ""),
                    "意图表达": case.get("expression_plan"),
                    "方向要求": (
                        direction_instruction(case["direction_plan"])
                        if case.get("direction_plan")
                        else None
                    ),
                    "judge_feedback": first_reason,
                    "expression_guidance": (case.get("probe_spec") or {}).get(
                        "expression_guidance"
                    ),
                    "forbidden_tokens": gt.get("forbidden_tokens") or [],
                }
                day_word_g2 = ((case.get("probe_spec") or {}).get("explicit_slots") or {}).get("day_word")
                for rep_try in range(2):
                    rep = client.call_json_sync(
                        model=gen_model,
                        system=(
                            "按 judge_feedback、意图表达与方向要求改写口语请求，符合 task_title 与 check_rule，"
                            "禁用 forbidden_tokens 和“反例/正例/任务/规则”等元词。"
                            '严格返回 JSON 对象：{"user_turn1": "修改后的自然口语请求"}。'
                        ),
                        user=json.dumps(repair_payload, ensure_ascii=False),
                        max_tokens=260,
                        temperature=0.45 + 0.15 * rep_try,
                        tag=f"rolling_qc_repair:{case['case_id']}:t{rep_try}",
                        bypass_cache=True,
                    )
                    cand = str(rep.get("user_turn1") or "").strip() if isinstance(rep, dict) else ""
                    local_errs = []
                    if not cand:
                        local_errs.append("empty")
                    else:
                        local_errs.extend(case_errors(case, cand))
                        local_errs.extend(expression_errors(case.get("expression_plan"), cand))
                        local_errs.extend(check_clean_text(cand))
                        local_errs.extend(check_relative_date_consistency(cand, day_word_g2))
                        if find_leaked_tokens(cand, gt.get("forbidden_tokens") or []):
                            local_errs.append("leaked_forbidden_tokens")
                    if local_errs:
                        repair_payload["previous_repair_errors"] = local_errs
                        continue
                    case["user_turn1"] = cand
                    payload["user_turn1"] = cand
                    resp = client.call_json_sync(
                        model=judge_model,
                        system=_ROLLING_JUDGE_SYSTEM,
                        user=json.dumps(payload, ensure_ascii=False),
                        max_tokens=160,
                        temperature=0.1,
                        tag=f"rolling_qc_judge_retry:{case['case_id']}:t{rep_try}",
                        bypass_cache=True,
                    )
                    ok = isinstance(resp, dict) and resp.get("passed") is True
                    if ok:
                        break
                    repair_payload["judge_feedback"] = str(resp.get("reason") or "judge_rejected") if isinstance(resp, dict) else "invalid_judge_payload"
            elif not ok and case.get("input_modality") == "semi_structured_3gpp_opt1":
                first_reason = (
                    str(resp.get("reason") or "judge_rejected")
                    if isinstance(resp, dict)
                    else "invalid_judge_payload"
                )
                repair_payload = {
                    "original_json": case.get("user_turn1", ""),
                    "task_title": case.get("task_title", ""),
                    "judge_feedback": first_reason,
                    "expression_guidance": (case.get("probe_spec") or {}).get(
                        "expression_guidance"
                    ),
                    "expected_slots": gt.get("expected_slots") or {},
                    "forbidden_tokens": gt.get("forbidden_tokens") or [],
                }
                rep = client.call_json_sync(
                    model=gen_model,
                    system=(
                        "按 judge_feedback 与 expression_guidance 修正 3GPP Option-1 半结构化 JSON 表单，"
                        "必须严格保留原有 8 个顶层字段名（Intent ID, Issuer/Owner, Intent Priority, "
                        "Intent type, Intent Description, Object, Constraint, target），不得增删字段，"
                        "禁用 forbidden_tokens 与元词。严格返回修正后的 8 字段 JSON 对象。"
                    ),
                    user=json.dumps(repair_payload, ensure_ascii=False),
                    max_tokens=420,
                    temperature=0.3,
                    tag=f"rolling_qc_repair_3gpp:{case['case_id']}",
                )
                if isinstance(rep, dict):
                    rep = pin_form(case,rep)
                    cand = json.dumps(rep, ensure_ascii=False)
                    if not case_errors(case,cand) and not validate_3gpp_opt1_payload(cand) and not find_leaked_tokens(
                        cand, gt.get("forbidden_tokens") or []
                    ):
                        case["user_turn1"] = cand
                        case["user_turn1_structured_opt1"] = rep
                        payload["user_turn1"] = cand
                        resp = client.call_json_sync(
                            model=judge_model,
                            system=_ROLLING_JUDGE_SYSTEM,
                            user=json.dumps(payload, ensure_ascii=False),
                            max_tokens=160,
                            temperature=0.1,
                            tag=f"rolling_qc_judge_retry:{case['case_id']}",
                        )
                        ok = isinstance(resp, dict) and resp.get("passed") is True
            if ok:
                passed += 1
            else:
                reason = resp.get("reason") if isinstance(resp, dict) else "invalid_judge_payload"
                issues.append(
                    {
                        "case_id": case["case_id"],
                        "reason": str(reason or "judge_rejected"),
                    }
                )
    return {
        "judge_model": judge_model,
        "total_cases": total,
        "passed_cases": passed,
        "pass_rate": round(passed / max(total, 1), 4),
        "issues": issues[:30],
    }


def _validate_vectors(vectors: list[list[float]], expected_count: int) -> None:
    if len(vectors) != expected_count:
        raise ValueError(f"向量数量不匹配: expected={expected_count}, got={len(vectors)}")
    dim = len(vectors[0]) if vectors else 0
    if dim == 0:
        raise ValueError("返回空维度向量")
    for idx, vec in enumerate(vectors):
        if len(vec) != dim or not all(math.isfinite(x) for x in vec) or not any(vec):
            raise ValueError(f"第 {idx} 条向量非法（维度异常、含 NaN/Inf 或全零）")


def _dedup_surface_text(case: dict[str, Any]) -> str:
    raw = str(case.get("user_turn1") or "")
    if case.get("input_modality") != "semi_structured_3gpp_opt1":
        return raw
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            desc = str(obj.get("Intent Description") or obj.get("Intent description") or "")
            tgt = str(obj.get("Object") or obj.get("Target object") or "")
            cons = str(obj.get("Constraint") or "")
            goal = str(obj.get("target") or "")
            return f"{desc} | {tgt} | {cons} | {goal}".strip(" |")
    except Exception:
        pass
    return raw


def run_gate3_embedding_dedup(
    rows: list[dict[str, Any]],
    client: DashScopeClient,
    cfg: dict[str, Any],
    *,
    threshold: float = 0.96,
) -> dict[str, Any]:
    """Compute pairwise cosine similarity across all Stage B queries (NL + 3GPP descriptions)."""
    emb_model = str(cfg["llm"].get("embedding_model") or "text-embedding-v4").strip()
    gen_model = str(cfg["llm"].get("generator_model") or "").strip()
    items: list[tuple[str, str, dict[str, Any]]] = []
    for row in rows:
        for case in row.get("stage_b_eval_cases", []):
            items.append((case["case_id"], _dedup_surface_text(case), case))
    if len(items) < 2:
        return {
            "embedding_model": emb_model,
            "checked_cases": len(items),
            "threshold": threshold,
            "max_cosine": 0.0,
            "near_duplicate_count": 0,
            "near_duplicate_pairs": [],
        }

    def _embed_and_scan() -> tuple[float, int, list[dict[str, Any]]]:
        texts = [_dedup_surface_text(c) for _, _, c in items]
        vectors: list[list[float]] = []
        for start in range(0, len(texts), 10):
            batch = texts[start : start + 10]
            batch_vecs = client.embed_texts(batch)
            _validate_vectors(batch_vecs, len(batch))
            vectors.extend(batch_vecs)

        m_cos = 0.0
        n_cnt = 0
        dups: list[dict[str, Any]] = []
        for i in range(len(vectors)):
            for j in range(i + 1, len(vectors)):
                sim = float(cosine_similarity(vectors[i], vectors[j]))
                if sim > m_cos:
                    m_cos = sim
                if sim >= threshold:
                    n_cnt += 1
                    if len(dups) < 20:
                        dups.append(
                            {
                                "case_a": items[i][0],
                                "case_b": items[j][0],
                                "idx_a": i,
                                "idx_b": j,
                                "cosine": round(sim, 4),
                            }
                        )
        return m_cos, n_cnt, dups

    max_cos, near_dup_count, near_dups = _embed_and_scan()
    for div_round in range(2):
        if not (near_dup_count > 0 and gen_model):
            break
        repaired_indices: set[int] = set()
        for pair in near_dups[:10]:
            ia, ib = pair["idx_a"], pair["idx_b"]
            if ib in repaired_indices:
                continue
            repaired_indices.add(ib)
            case_a = items[ia][2]
            case_b = items[ib][2]
            if case_b.get("input_modality") == "semi_structured_3gpp_opt1":
                continue
            gt_b = case_b.get("expected_gt") or {}
            day_word = ((case_b.get("probe_spec") or {}).get("explicit_slots") or {}).get("day_word")
            div_payload = {
                "original": case_b.get("user_turn1", ""),
                "task_title": case_b.get("task_title", ""),
                "意图表达": case_b.get("expression_plan"),
                "avoid_similar_phrasing": case_a.get("user_turn1", ""),
                "expression_guidance": (case_b.get("probe_spec") or {}).get("expression_guidance"),
                "required_day_word": day_word,
                "forbidden_tokens": gt_b.get("forbidden_tokens") or [],
            }
            rep = client.call_json_sync(
                model=gen_model,
                system=(
                    "请大幅换用不同的日常口语句式、语气与具体背景细节重写 original，保持 task_title 对应的核心诉求与 required_day_word（如今天/明天）不变，"
                    "明显拉开与 avoid_similar_phrasing 的用词和句式差异，严禁出现 forbidden_tokens 中的词或跨天日期词冲突。"
                    '严格返回 JSON 对象：{"user_turn1": "改写后的口语请求"}。'
                ),
                user=json.dumps(div_payload, ensure_ascii=False),
                max_tokens=260,
                temperature=min(0.95, 0.8 + 0.1 * div_round),
                tag=f"rolling_qc_diversify_v3:{case_b['case_id']}:r{div_round}",
                bypass_cache=(div_round > 0),
            )
            cand = str(rep.get("user_turn1") or "").strip() if isinstance(rep, dict) else ""
            if (
                cand
                and not case_errors(case_b,cand)
                and not expression_errors(case_b.get("expression_plan"),cand)
                and not check_clean_text(cand)
                and not check_relative_date_consistency(cand, day_word)
                and not find_leaked_tokens(cand, gt_b.get("forbidden_tokens") or [])
            ):
                case_b["user_turn1"] = cand
        max_cos, near_dup_count, near_dups = _embed_and_scan()

    clean_dups = [
        {"case_a": d["case_a"], "case_b": d["case_b"], "cosine": d["cosine"]} for d in near_dups
    ]
    return {
        "embedding_model": emb_model,
        "checked_cases": len(items),
        "threshold": threshold,
        "max_cosine": round(max_cos, 4),
        "near_duplicate_count": near_dup_count,
        "near_duplicate_pairs": clean_dups,
    }


def run_rolling_qc(
    rows: list[dict[str, Any]],
    *,
    mode: str,
    cfg: dict[str, Any],
    client: DashScopeClient | None = None,
    strict_llm_gates: bool = True,
) -> dict[str, Any]:
    """Execute Gate 1 always; execute & enforce Gates 2 & 3 when ``mode == 'use_llm'``."""
    if mode not in ("dry_run", "use_llm"):
        raise ValueError(f"未知生成模式: {mode!r}")

    gate1 = run_gate1_deterministic(rows)
    report: dict[str, Any] = {"gate1_deterministic": gate1}
    if not gate1["passed"]:
        raise ValueError(f"滚动样本未通过 Gate 1 确定性规则校验: {gate1['errors'][:5]}")

    if mode == "use_llm":
        if client is None:
            raise ValueError("use_llm 模式必须提供真实 DashScopeClient 执行异构审计与向量去重")
        gate2 = run_gate2_semantic_audit(rows, client, cfg)
        report["gate2_semantic_audit"] = gate2
        if strict_llm_gates and gate2["passed_cases"] < gate2["total_cases"]:
            raise ValueError(
                f"Gate 2 异构语义审计未全量通过 ({gate2['passed_cases']}/{gate2['total_cases']}): "
                f"{gate2['issues'][:3]}"
            )
        gate3 = run_gate3_embedding_dedup(rows, client, cfg)
        report["gate3_embedding_dedup"] = gate3
        # 语义修复和去重都可能改写首轮，最终交付前重新检查。
        final_check = run_gate1_deterministic(rows)
        report["gate1_after_rewrite"] = final_check
        if not final_check["passed"]:
            raise ValueError(f"改写后未通过 Gate 1：{final_check['errors'][:5]}")
        if strict_llm_gates and gate3["near_duplicate_count"] > 0:
            raise ValueError(
                f"Gate 3 向量去重检出 {gate3['near_duplicate_count']} 对高相似重复 "
                f"(max_cosine={gate3['max_cosine']}): {gate3['near_duplicate_pairs'][:3]}"
            )
    return report
