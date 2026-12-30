"""Real DashScope LLM rendering, heterogeneous semantic audit, and dual-level embedding dedup
for the persona-free hierarchical generation pipeline.

Strict rules:
  - Never fabricate API calls or silently fall back to dry-run templates when --use-llm is active.
  - Use heterogeneous models from configs/default.json (generator_model != judge_model).
  - Record honest first-pass telemetry, audit scores, and cosine similarity matrices.
"""

from __future__ import annotations

import json
from src.pipeline.expression_render import expression_plan, expression_errors
import logging
import time
from typing import Any

from src.pipeline.llm_client import DashScopeClient, cosine_similarity
from src.pipeline.llm_generator import (
    REQUIRED_3GPP_OPT1_KEYS,
    check_clean_text,
    check_relative_date_consistency,
)
from src.pipeline.material_pool import validate_3gpp_opt1_payload
from src.pipeline.prompts.audit_prompts import SEMANTIC_AUDIT_SYSTEM, STAGE_A_FAITHFULNESS_SYSTEM
from src.pipeline.prompts.dialogue_prompts import (
    STAGE_A_AGENT_TURN_SYSTEM,
    STAGE_A_SEMI_STRUCTURED_TURN_SYSTEM,
    STAGE_A_USER_TURN_SYSTEM,
    STAGE_B_PROBE_SYSTEM,
)
from src.pipeline.rolling_qc import find_leaked_tokens

logger = logging.getLogger(__name__)


def _format_kqi_for_prompt(kqi: dict[str, Any] | None) -> str:
    if not kqi:
        return "无指定参数"
    parts: list[str] = []
    if kqi.get("resolution") is not None:
        parts.append(f"分辨率{kqi['resolution']}P")
    if kqi.get("rtt_ms") is not None:
        parts.append(f"时延不超过{kqi['rtt_ms']}毫秒")
    if kqi.get("jitter_ms") is not None:
        parts.append(f"抖动不超过{kqi['jitter_ms']}毫秒")
    if kqi.get("bitrate_kbps") is not None and kqi.get("resolution") is None:
        parts.append(f"传输速率{int(kqi['bitrate_kbps']) // 1000}兆每秒")
    return "，".join(parts) or "常规保障"


def _render_stage_a_event(
    ev: dict[str, Any],
    tone: str,
    client: DashScopeClient,
    model: str,
    temperature: float,
) -> dict[str, Any]:
    """Render one Stage A dialogue event (natural language or 3GPP Option-1 8-field form)."""
    modality = ev.get("input_modality", "natural_language")
    orig_turns = ev.get("dialogue_turns") or []
    base_user = orig_turns[0]["content"] if orig_turns else ""
    is_change = "变更" in str(ev.get("interaction_spec", {})) or "临时" in base_user
    kqi_desc = _format_kqi_for_prompt(ev.get("kqi"))
    app_cn = ev["app"]
    for t in orig_turns:
        if "腾讯会议" in t["content"]:
            app_cn = "腾讯会议"
        elif "抖音" in t["content"]:
            app_cn = "抖音"
        elif "微信" in t["content"]:
            app_cn = "微信"
        elif "百度网盘" in t["content"]:
            app_cn = "百度网盘"
        elif "哔哩哔哩" in t["content"]:
            app_cn = "哔哩哔哩"
        elif "王者荣耀" in t["content"]:
            app_cn = "王者荣耀"
    retries = 0
    user_content = base_user

    if modality == "semi_structured_3gpp_opt1":
        skeleton = json.loads(base_user)
        for attempt in range(3):
            payload = {
                "semi_structured_3gpp_opt1": skeleton,
                "turn_goal": (
                    f"提交{ev['venue']}{app_cn}{ev['sub_service']}的临时保障调整（{kqi_desc}），本周生效到期恢复原配置"
                    if is_change
                    else f"提交{ev['venue']}{app_cn}{ev['sub_service']}的网络体验保障申请（{kqi_desc}，时长1小时）"
                ),
                "user_experience_req": kqi_desc,
                "turn_forbidden": ["MOS", "KQI", "46000", "rtt_ms", "loss_ratio", "bitrate_kbps"],
            }
            resp = client.call_json_sync(
                model=model,
                system=STAGE_A_SEMI_STRUCTURED_TURN_SYSTEM,
                user=json.dumps(payload, ensure_ascii=False),
                max_tokens=420,
                temperature=min(0.35, temperature),
                tag=f"hier_a_semi:{ev['node_id']}:a{attempt}",
            )
            raw_obj = resp.get("content")
            if isinstance(raw_obj, dict):
                cand = json.dumps({k: str(raw_obj.get(k, "")).strip() for k in REQUIRED_3GPP_OPT1_KEYS if k in raw_obj}, ensure_ascii=False)
                # Preserve extra keys if model emitted them so validator catches cleanly
                if set(raw_obj.keys()) != set(REQUIRED_3GPP_OPT1_KEYS):
                    cand = json.dumps(raw_obj, ensure_ascii=False)
            else:
                cand = str(raw_obj or "")
            errs = validate_3gpp_opt1_payload(cand)
            if not errs:
                user_content = cand
                break
            retries += 1
            logger.warning("Stage A 3GPP render retry %d for %s: %s", attempt + 1, ev["node_id"], errs)
        else:
            raise RuntimeError(f"Stage A 3GPP 表单渲染 3 次仍未通过 8 字段校验 ({ev['node_id']}): {errs}")
    else:
        for attempt in range(3):
            payload = {
                "user_style": tone,
                "venue": ev["venue"],
                "app_name": app_cn,
                "sub_service": ev["sub_service"],
                "turn_goal": (
                    f"告知本周在{ev['venue']}用{app_cn}做{ev['sub_service']}先临时改成{kqi_desc}，下周恢复原设置"
                    if is_change
                    else f"请求今天在{ev['venue']}用{app_cn}做{ev['sub_service']}时开启1小时保障，要求{kqi_desc}"
                ),
                "user_experience_req": kqi_desc,
                "turn_forbidden": ["MOS", "KQI", "46000", "rtt_ms", "loss_ratio", "bitrate_kbps", "反例", "程序记忆"],
                "seed_hint": ev["node_id"],
                "意图表达":ev.get("expression_plan"),
            }
            resp = client.call_json_sync(
                model=model,
                system=STAGE_A_USER_TURN_SYSTEM,
                user=json.dumps(payload, ensure_ascii=False),
                max_tokens=240,
                temperature=temperature + attempt * 0.05,
                tag=f"hier_a_user:{ev['node_id']}:a{attempt}",
            )
            cand = str(resp.get("content") or "").strip()
            errs = check_clean_text(cand) + expression_errors(ev.get("expression_plan"),cand)
            if not errs:
                user_content = cand
                break
            retries += 1
            logger.warning("Stage A user render retry %d for %s: %s", attempt + 1, ev["node_id"], errs)
        else:
            raise RuntimeError(f"Stage A 用户语句渲染 3 次仍未通过洁净校验 ({ev['node_id']}): {errs}")

    # Render concise assistant confirmation turn
    agent_content = orig_turns[1]["content"] if len(orig_turns) > 1 else ""
    for attempt in range(3):
        a_payload = {
            "user_message": user_content,
            "agent_goal": (
                f"确认已登记在{ev['venue']}的{app_cn}临时保障（{kqi_desc}），本周有效并在到期后恢复原配置，干净收尾不反问。"
                if is_change
                else f"确认已在{ev['venue']}开启{app_cn}{ev['sub_service']}保障（{kqi_desc}，时长1小时），干净收尾不反问。"
            ),
            "is_final_turn": True,
        }
        resp = client.call_json_sync(
            model=model,
            system=STAGE_A_AGENT_TURN_SYSTEM,
            user=json.dumps(a_payload, ensure_ascii=False),
            max_tokens=220,
            temperature=0.35,
            tag=f"hier_a_agent:{ev['node_id']}:a{attempt}",
        )
        cand_a = str(resp.get("content") or "").strip()
        errs_a = check_clean_text(cand_a, is_final_agent=True)
        if not errs_a:
            agent_content = cand_a
            break
        retries += 1
        logger.warning("Stage A agent render retry %d for %s: %s", attempt + 1, ev["node_id"], errs_a)
    else:
        raise RuntimeError(f"Stage A 助手回复渲染 3 次仍未通过洁净校验 ({ev['node_id']}): {errs_a}")

    ev["dialogue_turns"] = [
        {"role": "user", "content": user_content},
        {"role": "assistant", "content": agent_content},
    ]
    return {"node_id": ev["node_id"], "modality": modality, "retries": retries}


def _render_stage_b_case(
    case: dict[str, Any],
    tone: str,
    anchor_date: str,
    client: DashScopeClient,
    model: str,
    temperature: float,
    *,
    avoid_phrasing: str | None = None,
    attempt_offset: int = 0,
) -> dict[str, Any]:
    """Render one Stage B eval case (natural language or 3GPP Option-1 8-field form)."""
    modality = case.get("input_modality", "natural_language")
    scenario = case["eval_scenario"]
    tid = case["task_id"]
    objs = case["business_objects"]
    day_word = case.get("day_word", "今天")
    venue = case.get("venue", "")
    alias_hint = case.get("alias_hint", "")
    retries = 0

    explicit_slots: dict[str, Any] = {
        "day_word": day_word,
        "tone": tone,
        "five_slot_expression": case.get("five_slot_expression"),
        "eval_scenario": scenario,
        "venue": venue,
    }
    hidden_slots: dict[str, Any] = {}
    forbidden_tokens: list[str] = ["MOS", "KQI", "46000", "rtt_ms", "loss_ratio", "bitrate_kbps"]

    if case.get("rewrite_only"):
        explicit_slots = {
            "original": case["user_turn1"],
            "tone": tone,
            "task_goal": scenario,
            "variation_seed": case["case_id"],
        }
        probe = case.get("probe_spec") or {}
        gold = case.get("gold_intent_template") or {}
        if probe:
            explicit_slots.update(probe["explicit_slots"])
            for key in ("app_cn", "sub_service"):
                explicit_slots[key] = gold[key]
            explicit_slots["expression_guidance"] = probe["expression_guidance"]
            forbidden_tokens.extend(probe["forbidden_tokens"])
        if case.get("expression_hints"):
            explicit_slots["expression_hints"] = case["expression_hints"]
        for tok in case.get("forbidden_tokens") or []:
            if tok and tok not in forbidden_tokens:
                forbidden_tokens.append(tok)
    elif tid == "I3_NEG_OOD_REFUSAL":
        explicit_slots["request_content"] = "询问本月手机话费账单或家宽到期时间等非网络保障域外问题（不要提移动网络体验保障）"
    elif scenario == "依据不足与澄清":
        p = objs[0]
        explicit_slots["app"] = p["app_cn"]
        explicit_slots["sub_service"] = p["sub_service"]
        explicit_slots["instruction"] = (
            f"用户{day_word}想用{p['app_cn']}开展{p['sub_service']}并希望开启保障，但刻意不说明具体画质分辨率和时延上限"
        )
        hidden_slots["missing_kqi"] = p["kqi_label"]
        if p["kqi"] and p["kqi"].get("resolution"):
            forbidden_tokens.append(f"{p['kqi']['resolution']}P")
        if p["kqi"] and p["kqi"].get("rtt_ms"):
            forbidden_tokens.append(f"{p['kqi']['rtt_ms']}ms")
            forbidden_tokens.append(f"{p['kqi']['rtt_ms']}毫秒")
    elif scenario == "正确复用":
        p = objs[0]
        explicit_slots["app"] = p["app_cn"]
        explicit_slots["sub_service"] = p["sub_service"]
        explicit_slots["use_habit_phrase"] = alias_hint or "按老规矩"
        explicit_slots["instruction"] = (
            f"用户{day_word}在{venue}用{p['app_cn']}处理{alias_hint}，要求沿用平时习惯开启1小时保障，绝不提前说出具体分辨率或毫秒数"
        )
        hidden_slots["memory_kqi"] = p["kqi_label"]
        if p["kqi"] and p["kqi"].get("resolution"):
            forbidden_tokens.append(f"{p['kqi']['resolution']}P")
    elif scenario == "显式覆盖与防误用":
        p = objs[0]
        explicit_slots["app"] = p["app_cn"]
        explicit_slots["sub_service"] = p["sub_service"]
        explicit_slots["explicit_kqi"] = p["kqi_label"]
        explicit_slots["instruction"] = (
            f"用户{day_word}在{venue}用{p['app_cn']}做{p['sub_service']}，明确声明不按以前习惯，这次必须按{p['kqi_label']}保障1小时"
        )
    elif len(objs) >= 2:
        explicit_slots["multi_objects"] = [
            {"app": o["app_cn"], "sub_service": o["sub_service"], "kqi": o["kqi_label"]} for o in objs
        ]
        explicit_slots["instruction"] = f"用户{day_word}晚间同时并行保障这两个业务，完整说出各自画质/速率与时延要求"
    else:
        p = objs[0]
        explicit_slots["app"] = p["app_cn"]
        explicit_slots["sub_service"] = p["sub_service"]
        explicit_slots["explicit_kqi"] = p["kqi_label"]

    if avoid_phrasing:
        explicit_slots["avoid_similar_phrasing"] = f"请换一种完全不同的口语句式与场景开头，避免与以下句子雷同：{avoid_phrasing}"

    payload: dict[str, Any] = {
        "case_id": case["case_id"],
        "input_modality": modality,
        "anchor_date": anchor_date,
        "explicit_slots": explicit_slots,
        "hidden_slots": hidden_slots,
        "forbidden_tokens": forbidden_tokens,
        "expected_interaction_mode": case["interaction_mode"],
    }
    if modality == "semi_structured_3gpp_opt1":
        payload["semi_structured_3gpp_opt1"] = json.loads(case["user_turn1"])

    if modality != "semi_structured_3gpp_opt1":
        payload["意图表达"] = case.get("expression_plan")
    last_errs: list[str] = []
    for attempt in range(3):
        resp = client.call_json_sync(
            model=model,
            system=(
                "仅改写用户原话，遵守 expression_guidance，保持原意与请求范围。"
                "若提供 expression_hints，请自然融入对应的话语铺垫、"
                "句式修饰或节奏特征；严禁出现 forbidden_tokens 中的任何词。"
                '返回 JSON 对象 {"user_turn1":"改写结果"}。'
                if case.get("rewrite_only")
                else STAGE_B_PROBE_SYSTEM
            ),
            user=json.dumps(payload, ensure_ascii=False),
            max_tokens=480,
            temperature=(0.3 if modality == "semi_structured_3gpp_opt1" else temperature) + attempt * 0.08,
            tag=f"hier_b:{case['case_id']}:o{attempt_offset}:a{attempt}",
        )
        raw_u = resp.get("user_turn1")
        if isinstance(raw_u, dict):
            cand = json.dumps(raw_u, ensure_ascii=False)
        else:
            cand = str(raw_u or "").strip()
        sim_rule = str(resp.get("simulator_reply_rule") or "").strip()

        if modality == "semi_structured_3gpp_opt1":
            errs = validate_3gpp_opt1_payload(cand)
        else:
            errs = check_clean_text(cand) + expression_errors(case.get("expression_plan"),cand)
            if tid != "I3_NEG_OOD_REFUSAL" and not case.get("rewrite_only"):
                errs.extend(check_relative_date_consistency(cand, day_word))
            for tok in find_leaked_tokens(cand, forbidden_tokens):
                errs.append(f"leaked_forbidden_token:{tok}")
            if case.get("rewrite_only") and case.get("probe_spec"):
                from src.pipeline.rolling_qc import run_gate1_deterministic

                probe_case = {
                    **case,
                    "user_turn1": cand,
                    "expected_gt": case.get("expected_gt") or case.get("gold_answer_slots") or {"expected_slots": case.get("gold_intent_template") or {}},
                }
                g1_check = run_gate1_deterministic(
                    [{"persona_id": "render_check", "stage_a_events": [], "stage_b_eval_cases": [probe_case]}]
                )
                _TEXT_G1_PREFIXES = (
                    "STAGE_B_INVALID_PROBE:",
                    "STAGE_B_LIVE_SUB_CONFUSION:",
                    "STAGE_B_LEAK_TOKEN:",
                    "STAGE_B_MINIMUM_INTENT:",
                    "STAGE_B_DIRTY_TEXT:",
                )
                errs.extend(e for e in g1_check["errors"] if e.startswith(_TEXT_G1_PREFIXES))
        if not errs:
            case["user_turn1"] = cand
            if sim_rule:
                case["simulator_reply_rule"] = sim_rule
            return {"case_id": case["case_id"], "modality": modality, "retries": retries}
        last_errs = errs
        retries += 1
        logger.warning("Stage B render retry %d for %s: %s", attempt + 1, case["case_id"], errs)

    raise RuntimeError(f"Stage B 渲染 3 次仍未通过校验 ({case['case_id']}): {last_errs}")


def render_samples_with_llm(
    samples: list[dict[str, Any]],
    client: DashScopeClient,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Render Stage A dialogues and Stage B queries via DashScope generator_model."""
    t0 = time.perf_counter()
    model = cfg["llm"]["generator_model"]
    temp = float(cfg["llm"].get("temperature", 0.65))
    stage_a_stats: list[dict[str, Any]] = []
    stage_b_stats: list[dict[str, Any]] = []

    for s in samples:
        tone = s["materials_used"]["tone"]
        anchor_date = s["materials_used"]["anchor_date"]
        for ev in s["stage_a_events"]:
            if ev["carrier"] == "dialogue":
                ev["expression_plan"] = expression_plan(ev["node_id"],s.get("factor_paths", []),history=True)
                stage_a_stats.append(_render_stage_a_event(ev, tone, client, model, temp))
        for case in s["stage_b_eval_cases"]:
            case["expression_plan"] = expression_plan(case["case_id"],s.get("factor_paths", []))
            stage_b_stats.append(_render_stage_b_case(case, tone, anchor_date, client, model, temp))

    return {
        "generator_model": model,
        "stage_a_rendered": len(stage_a_stats),
        "stage_b_rendered": len(stage_b_stats),
        "total_retries": sum(x["retries"] for x in stage_a_stats) + sum(x["retries"] for x in stage_b_stats),
        "elapsed_sec": round(time.perf_counter() - t0, 2),
    }


def run_hierarchical_semantic_audit(
    samples: list[dict[str, Any]],
    client: DashScopeClient,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """QC Gate 2: Real heterogeneous judge_model audit for Stage B alignment & Stage A faithfulness."""
    t0 = time.perf_counter()
    judge_model = cfg["llm"]["judge_model"]
    min_score = float(cfg["qc"].get("llm_audit_min_score", 3.5))
    if judge_model == cfg["llm"]["generator_model"]:
        raise ValueError(f"语义审计必须使用异构模型，当前 generator_model == judge_model == {judge_model}")

    # 1. Stage B case-level semantic audit (100% of pilot Stage B cases)
    b_reqs: list[dict[str, Any]] = []
    b_meta: list[tuple[str, dict[str, Any]]] = []
    for s in samples:
        mem_ctx = {
            "package_tier": s["profile"]["package_cn"],
            "history_scope": s["source_plan_summary"]["history_scope"],
            "final_gold_memory_state": s["final_gold_memory_state"],
        }
        for c in s["stage_b_eval_cases"]:
            b_meta.append((s["persona_id"], c))
            b_reqs.append(
                {
                    "model": judge_model,
                    "system": SEMANTIC_AUDIT_SYSTEM,
                    "user": json.dumps(
                        {
                            "case_id": c["case_id"],
                            "task_id": c["task_id"],
                            "task_title": c["task_title"],
                            "eval_scenario": c["eval_scenario"],
                            "requires_memory": c["retrieval_policy"] == "必须召回并应用",
                            "input_modality": c.get("input_modality", "natural_language"),
                            "expected_interaction_mode": c["interaction_mode"],
                            "user_turn1": c["user_turn1"],
                            "simulator_reply_rule": c.get("simulator_reply_rule"),
                            "five_slot_expression": c.get("five_slot_expression"),
                            "gold_intent_template": c["gold_answer_slots"],
                            "stage_a_memory_context": mem_ctx,
                        },
                        ensure_ascii=False,
                    ),
                    "max_tokens": 420,
                    "temperature": 0.1,
                    "tag": f"hier_audit_b:{c['case_id']}",
                }
            )

    b_resps = client.batch_call_json(b_reqs) if b_reqs else []
    stage_b_details: list[dict[str, Any]] = []
    b_scores: list[float] = []
    b_passed = 0
    for (sid, c), r in zip(b_meta, b_resps):
        overall = float(r.get("overall_score") or 0.0)
        ok = bool(r.get("passed")) and overall >= min_score
        if ok:
            b_passed += 1
        b_scores.append(overall)
        stage_b_details.append(
            {
                "sample_id": sid,
                "case_id": c["case_id"],
                "task_id": c["task_id"],
                "input_modality": c.get("input_modality", "natural_language"),
                "clarity": r.get("clarity"),
                "naturalness": r.get("naturalness"),
                "anti_leakage": r.get("anti_leakage"),
                "alignment": r.get("alignment"),
                "overall_score": round(overall, 2),
                "passed": ok,
                "issues": r.get("issues") or [],
            }
        )

    # 2. Stage A reverse faithfulness audit (every sample with non-empty history)
    a_reqs: list[dict[str, Any]] = []
    a_sids: list[str] = []
    for s in samples:
        if not s["stage_a_events"]:
            continue
        a_sids.append(s["persona_id"])
        compact_events = [
            {
                "node_id": e["node_id"],
                "timestamp": e["timestamp"],
                "carrier": e["carrier"],
                "input_modality": e.get("input_modality"),
                "venue": e.get("venue"),
                "dialogue_turns": e.get("dialogue_turns"),
                "ticket_payload": e.get("ticket_payload"),
            }
            for e in s["stage_a_events"]
        ]
        a_reqs.append(
            {
                "model": judge_model,
                "system": STAGE_A_FAITHFULNESS_SYSTEM,
                "user": json.dumps(
                    {
                        "sample_id": s["persona_id"],
                        "stage_a_events": compact_events,
                        "final_gold_memory_state": s["final_gold_memory_state"],
                    },
                    ensure_ascii=False,
                ),
                "max_tokens": 360,
                "temperature": 0.1,
                "tag": f"hier_audit_a:{s['persona_id']}",
            }
        )

    a_resps = client.batch_call_json(a_reqs) if a_reqs else []
    stage_a_details: list[dict[str, Any]] = []
    a_scores: list[float] = []
    a_passed = 0
    for sid, r in zip(a_sids, a_resps):
        overall = float(r.get("overall_score") or 0.0)
        ok = bool(r.get("passed")) and overall >= min_score
        if ok:
            a_passed += 1
        a_scores.append(overall)
        stage_a_details.append(
            {
                "sample_id": sid,
                "derivable_score": r.get("derivable_score"),
                "completeness_score": r.get("completeness_score"),
                "overall_score": round(overall, 2),
                "passed": ok,
                "issues": r.get("issues") or [],
            }
        )

    return {
        "enabled": True,
        "judge_model": judge_model,
        "min_score": min_score,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
        "stage_b_total": len(stage_b_details),
        "stage_b_passed": b_passed,
        "stage_b_avg_score": round(sum(b_scores) / len(b_scores), 2) if b_scores else None,
        "stage_b_details": stage_b_details,
        "stage_a_total": len(stage_a_details),
        "stage_a_passed": a_passed,
        "stage_a_avg_score": round(sum(a_scores) / len(a_scores), 2) if a_scores else None,
        "stage_a_details": stage_a_details,
        "all_passed": (b_passed == len(stage_b_details)) and (a_passed == len(stage_a_details)),
    }


def run_hierarchical_embedding_dedup(
    samples: list[dict[str, Any]],
    client: DashScopeClient,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """QC Gate 3: Dual-level text-embedding-v4 cosine similarity (global cross-sample + intra-sample)."""
    t0 = time.perf_counter()
    emb_model = cfg["llm"]["embedding_model"]
    emb_dim = int(cfg["llm"].get("embedding_dimensions", 1024))
    threshold = float(cfg["qc"].get("cosine_dedup_threshold", 0.88))
    max_resamples = int(cfg["qc"].get("max_dedup_resamples", 2))
    gen_model = cfg["llm"]["generator_model"]
    temp = float(cfg["llm"].get("temperature", 0.65))

    def _collect_and_score() -> tuple[
        list[tuple[dict[str, Any], dict[str, Any]]], list[dict[str, Any]], list[dict[str, Any]]
    ]:
        items = [
            (s, c)
            for s in samples
            for c in s["stage_b_eval_cases"]
            if c.get("user_turn1")
        ]
        texts = [c["user_turn1"] for _, c in items]
        vecs = client.embed_texts(texts) if texts else []
        global_pairs: list[dict[str, Any]] = []
        intra_pairs: list[dict[str, Any]] = []
        for i in range(len(items)):
            si, ci = items[i]
            for j in range(i + 1, len(items)):
                sj, cj = items[j]
                sim = round(cosine_similarity(vecs[i], vecs[j]), 4)
                entry = {
                    "case_a": ci["case_id"],
                    "sample_a": si["persona_id"],
                    "case_b": cj["case_id"],
                    "sample_b": sj["persona_id"],
                    "modality_a": ci.get("input_modality", "natural_language"),
                    "modality_b": cj.get("input_modality", "natural_language"),
                    "cosine": sim,
                    "over_threshold": sim >= threshold,
                }
                if si["persona_id"] == sj["persona_id"]:
                    intra_pairs.append(entry)
                else:
                    global_pairs.append(entry)
        global_pairs.sort(key=lambda x: -x["cosine"])
        intra_pairs.sort(key=lambda x: -x["cosine"])
        return items, global_pairs, intra_pairs

    items, first_global, first_intra = _collect_and_score()
    first_global_max = first_global[0]["cosine"] if first_global else 0.0
    first_intra_max = first_intra[0]["cosine"] if first_intra else 0.0

    # Auto-resample natural-language cases exceeding threshold
    resampled_cases: list[str] = []
    cur_global, cur_intra = first_global, first_intra
    case_by_id = {c["case_id"]: (s, c) for s, c in items}

    for r_idx in range(max_resamples):
        over = [p for p in (cur_global + cur_intra) if p["over_threshold"]]
        if not over:
            break
        touched = False
        for pair in over:
            if pair["modality_b"] != "natural_language":
                continue
            sb, cb = case_by_id[pair["case_b"]]
            _, ca = case_by_id[pair["case_a"]]
            _render_stage_b_case(
                cb,
                sb["materials_used"]["tone"],
                sb["materials_used"]["anchor_date"],
                client,
                gen_model,
                min(0.9, temp + 0.15),
                avoid_phrasing=ca["user_turn1"],
                attempt_offset=r_idx + 1,
            )
            resampled_cases.append(cb["case_id"])
            touched = True
        if not touched:
            break
        _, cur_global, cur_intra = _collect_and_score()

    final_global_max = cur_global[0]["cosine"] if cur_global else 0.0
    final_intra_max = cur_intra[0]["cosine"] if cur_intra else 0.0
    over_pairs = [p for p in (cur_global + cur_intra) if p["over_threshold"]]
    return {
        "enabled": True,
        "embedding_model": emb_model,
        "embedding_dimensions": emb_dim,
        "threshold": threshold,
        "total_stage_b_queries": len(items),
        "first_pass_global_max_cosine": first_global_max,
        "first_pass_intra_max_cosine": first_intra_max,
        "final_global_max_cosine": final_global_max,
        "final_intra_max_cosine": final_intra_max,
        "resampled_cases": resampled_cases,
        "over_threshold_count": len(over_pairs),
        "over_threshold_pairs": over_pairs,
        "top_global_pairs": cur_global[:8],
        "top_intra_pairs": cur_intra[:8],
        "passed": len(over_pairs) == 0,
        "elapsed_sec": round(time.perf_counter() - t0, 2),
    }
