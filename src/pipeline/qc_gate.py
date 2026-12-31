"""Two-stage automated QC gate (V3.1 deterministic hard checks + reload isolation + heterogeneous LLM audit)."""

from __future__ import annotations

import json
import logging
import random
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.capability_plan import validate_capability_plan
from src.pipeline.llm_generator import (
    EXACT_CALENDAR_DATE_RE,
    REQUIRED_3GPP_OPT1_KEYS,
    check_clean_text,
    check_relative_date_consistency,
)
from src.pipeline.memory_state_machine import (
    DIALOGUE_MANDATORY_ROLES,
    NOISE_ROLES,
    apply_node_to_memory,
    init_cold_memory_state,
    validate_memory_invariants,
)
from src.pipeline.prompts.audit_prompts import SEMANTIC_AUDIT_SYSTEM, STAGE_A_FAITHFULNESS_SYSTEM
from src.pipeline.rule_engine import BusinessRuleEngine
from src.pipeline.task_allocator import PRIMITIVE_SPECS

logger = logging.getLogger(__name__)

RES_MENTION_RE = re.compile(r"(2160|1080|720|540|480|360|270)\s*[pP]")

FORBIDDEN_AGENT_VIEW_KEYS = {
    "role",
    "coop_mode",
    "scope",
    "resolved_scope",
    "kpi",
    "passive_degradation",
    "memory_events",
    "gold_semantic_count",
    "gold_superseded_count",
    "gold_procedural_count",
    "gold_intent_template",
    "gold_3gpp_intent",
    "capability_plan",
    "gold_evidence_node_ids",
    "forbidden_evidence_node_ids",
    "user_simulator_spec",
    "hidden_slots",
    "final_gold_memory_state",
    "multi_point_snapshots",
    "node_truth_labels",
    "run_status",
    "subtype_id",
    "subtype_cn",
    "primitive",
    "eval_focus",
}


def verify_reverse_data_to_memory(sample: dict[str, Any]) -> list[str]:
    """First-class deterministic reverse QC (`data -> memory` without relying on blueprint)."""
    errors: list[str] = []
    events = sample.get("stage_a_events") or []
    ev_by_id = {e["node_id"]: e for e in events}

    # 1) Stage A semi-structured 3GPP Option-1 8-field JSON compliance
    for e in events:
        if e["carrier"] == "dialogue" and e.get("input_modality") == "semi_structured_3gpp_opt1":
            turns = e.get("dialogue_turns") or []
            if not turns:
                continue
            try:
                obj = json.loads(str(turns[0].get("content") or ""))
                if not isinstance(obj, dict):
                    errors.append(f"STAGE_A_OPT1_NOT_OBJECT:{e['node_id']}")
                else:
                    miss = [k for k in REQUIRED_3GPP_OPT1_KEYS if k not in obj or not str(obj[k]).strip()]
                    extra = sorted(set(obj.keys()) - set(REQUIRED_3GPP_OPT1_KEYS))
                    if miss:
                        errors.append(f"STAGE_A_OPT1_MISSING_KEYS:{e['node_id']}:{miss}")
                    if extra:
                        errors.append(f"STAGE_A_OPT1_EXTRA_KEYS:{e['node_id']}:{extra}")
            except Exception:
                errors.append(f"STAGE_A_OPT1_INVALID_JSON:{e['node_id']}")

    # 2) Every evidence_id in final_gold_memory_state must exist in non-noise realized Stage A events
    final_st = sample.get("final_gold_memory_state") or {}
    sem = final_st.get("semantic_memory") or {}
    for pref in list((sem.get("preferences") or {}).values()) + list(sem.get("superseded") or []):
        for eid in pref.get("source_episodes") or []:
            node = ev_by_id.get(eid)
            if node is None:
                errors.append(f"REVERSE_QC_DANGLING_EVIDENCE:{pref.get('key')}:{eid}")
            elif node.get("role") in NOISE_ROLES:
                errors.append(f"REVERSE_QC_NOISE_EVIDENCE:{pref.get('key')}:{eid}")

    for proc in final_st.get("procedural_memory") or []:
        seid = proc.get("source_episode")
        if seid and seid not in ev_by_id:
            errors.append(f"REVERSE_QC_DANGLING_PROC_EVIDENCE:{proc.get('strategy_id')}:{seid}")

    # 3) Every cell_venue_binding must be backed by both a ticket (cell_id) and a dialogue (venue)
    for cid, binfo in (final_st.get("cell_venue_bindings") or {}).items():
        eids = binfo.get("evidence_node_ids") or []
        carriers = {ev_by_id[eid]["carrier"] for eid in eids if eid in ev_by_id}
        if not ({"ticket", "dialogue"} <= carriers):
            errors.append(f"REVERSE_QC_UNBACKED_CELL_BINDING:{cid}:{eids}")
    return errors


def validate_sample_deterministic(
    sample: dict[str, Any],
    cfg: dict[str, Any],
    rule_engine: BusinessRuleEngine,
) -> dict[str, Any]:
    """Run all 100% deterministic V3.1 hard checks on one user sample."""
    errors: list[str] = []
    uid = sample["persona_id"]
    events = sample["stage_a_events"]
    freq_bands = (sample.get("sample_factor_card") or {}).get("frequency_bands") or cfg["memory"]["frequency_bands"]
    min_ticket_ratio = float(cfg["ratios"]["ticket_ratio_min"])
    pkg = sample["profile"]["package_tier"]
    mos_baseline = rule_engine.package_baseline(pkg)
    venues = set((sample["profile"].get("location_mapping_hidden") or {}).values())

    # 1) Ticket ratio lower bound
    n_ticket = sum(1 for e in events if e["carrier"] == "ticket")
    ticket_ratio = n_ticket / max(len(events), 1)
    if ticket_ratio < min_ticket_ratio and (events or sample.get("storyline_track") != "pure_intent"):
        errors.append(f"G4.1_TICKET_RATIO_LOW:{ticket_ratio:.2%}<{min_ticket_ratio:.0%}")

    # 2) Stage A chronological, carrier, zero-venue-leak, MOS baseline, short duration, evening scope, non-overlap, dialogue quality
    prev_ts = ""
    last_app_end: dict[str, str] = {}
    seen_record_ids: set[str] = set()
    uid = str(sample.get("persona_id") or "")
    for e in events:
        if prev_ts and e["timestamp"] < prev_ts:
            errors.append(f"NON_MONOTONIC_STAGE_A:{e['node_id']}")
        prev_ts = e["timestamp"]
        if e["role"] in DIALOGUE_MANDATORY_ROLES and e["carrier"] != "dialogue":
            errors.append(f"CARRIER_VIOLATION:{e['node_id']}:{e['role']}")

        if e["carrier"] == "ticket":
            tp = e.get("ticket_payload") or {}
            rid = str(tp.get("record_id") or "").strip()
            if not rid:
                errors.append(f"TICKET_MISSING_RECORD_ID:{e['node_id']}")
            elif rid in seen_record_ids:
                errors.append(f"DUPLICATE_TICKET_RECORD_ID:{e['node_id']}:{rid}")
            else:
                seen_record_ids.add(rid)
                if uid and f"_{uid}_" not in rid:
                    errors.append(f"TICKET_RECORD_ID_NOT_SCOPED:{e['node_id']}:{rid}")
            app_id = str(tp.get("app_id") or e.get("app") or "")
            t_start = str(tp.get("start_time") or e.get("timestamp") or "")
            t_end = str(tp.get("end_time") or "")
            if app_id and t_start and app_id in last_app_end and t_start < last_app_end[app_id]:
                errors.append(f"STAGE_A_TICKET_OVERLAP:{e['node_id']}:{app_id}:{t_start}<{last_app_end[app_id]}")
            if app_id and t_end and (app_id not in last_app_end or t_end > last_app_end[app_id]):
                last_app_end[app_id] = t_end
            payload_str = json.dumps(tp, ensure_ascii=False)
            if any(v and v in payload_str for v in venues):
                errors.append(f"U6.2_VENUE_LEAK_IN_TICKET:{e['node_id']}")
            raw_scope = str(e.get("scope") or "")
            if any(v and v in raw_scope for v in venues):
                errors.append(f"P0_6_PRE_DIALOGUE_VENUE_LEAK_IN_SCOPE:{e['node_id']}")
            if e["role"] == "short_ticket_noise" and int(tp.get("duration_min", 0)) < 1:
                errors.append(f"SHORT_NOISE_ZERO_DURATION:{e['node_id']}")
            if e.get("run_status") == "smooth" and not e.get("passive_degradation") and e.get("mos_observed") is not None:
                mos_val = float(e["mos_observed"])
                if mos_val < mos_baseline - 0.05:
                    errors.append(f"SMOOTH_TICKET_BELOW_BASELINE:{e['node_id']}:{mos_val:.2f}<{mos_baseline:.2f}")
            if raw_scope == "晚间固定娱乐":
                h = datetime.strptime(e["timestamp"], "%Y-%m-%d %H:%M:%S").hour
                app_cat = rule_engine.apps.get(e.get("app", ""), {}).get("category")
                if not (18 <= h <= 23):
                    errors.append(f"EVENING_SCOPE_BAD_HOUR:{e['node_id']}:h={h}")
                if app_cat != "entertainment":
                    errors.append(f"EVENING_SCOPE_NON_ENTERTAINMENT:{e['node_id']}:{e.get('app')}")
        else:
            turns = e.get("dialogue_turns") or []
            if not turns:
                errors.append(f"EMPTY_DIALOGUE_TURNS:{e['node_id']}")
            else:
                if turns[-1].get("role") != "assistant":
                    errors.append(f"STAGE_A_UNCLOSED_ON_USER:{e['node_id']}")
                allow_live = (
                    e.get("app") is None
                    or "live" in str(e.get("app")).lower()
                    or e.get("sub_service") == "开直播"
                    or e.get("role") == "clarify_learn"
                )
                for idx_t, t in enumerate(turns):
                    expected_r = "user" if idx_t % 2 == 0 else "assistant"
                    if t.get("role") != expected_r:
                        errors.append(f"STAGE_A_ROLE_REVERSAL:{e['node_id']}:t{idx_t + 1}")
                    is_final_a = (idx_t == len(turns) - 1) and expected_r == "assistant"
                    is_semi_t1 = (idx_t == 0) and (e.get("input_modality") == "semi_structured_3gpp_opt1")
                    raw_content = str(t.get("content", ""))
                    if is_semi_t1:
                        try:
                            obj = json.loads(raw_content)
                            raw_content = " ".join(str(v) for v in obj.values()) if isinstance(obj, dict) else raw_content
                        except Exception:
                            pass
                    t_errs = check_clean_text(
                        raw_content,
                        allow_live_words=allow_live if expected_r == "user" else True,
                        is_final_agent=is_final_a,
                    )
                    for te in t_errs:
                        errors.append(f"STAGE_A_TEXT_GUARD:{e['node_id']}:t{idx_t + 1}:{te}")

    # 3) Noise invariance on semantic & procedural memory
    state = init_cold_memory_state()
    for e in events:
        after, _ = apply_node_to_memory(state, e, frequency_bands=freq_bands)
        if e["role"] in NOISE_ROLES:
            if state["semantic_memory"] != after["semantic_memory"]:
                errors.append(f"U8.5_NOISE_POLLUTED_SEMANTIC:{e['node_id']}")
            if state["procedural_memory"] != after["procedural_memory"]:
                errors.append(f"U8.5_NOISE_POLLUTED_PROCEDURAL:{e['node_id']}")
        state = after

    # 4) Multi-checkpoint, Gold-First memory ledger invariants, Reverse Data->Memory QC, & E4 snapshot check
    errors.extend(validate_memory_invariants(sample.get("multi_point_snapshots") or [], events, venues))
    errors.extend(verify_reverse_data_to_memory(sample))
    snap_by_label = {s["checkpoint_label"]: s for s in sample.get("multi_point_snapshots") or []}
    if sample.get("e4_enabled"):
        if "Stage1_Freeze" not in snap_by_label or "StageA_End" not in snap_by_label:
            errors.append(f"E4_MISSING_STAGE_SNAPSHOTS:{sorted(snap_by_label.keys())}")

    # 5) Stage B case checks
    stage_a_end_ts = events[-1]["timestamp"] if events else ""
    seen_prims: dict[str, int] = {}
    failed_case_ids: list[str] = []

    for case in sample.get("stage_b_eval_cases") or []:
        cid = case["case_id"]
        c_errs: list[str] = []
        prim = case.get("primitive", "")
        mode = case.get("expected_interaction_mode", "")
        modality = case.get("input_modality", "natural_language")

        # Per-user duplicate primitive check (<= 1, excluding explicit refill)
        if not case.get("is_refill"):
            seen_prims[prim] = seen_prims.get(prim, 0) + 1
            if seen_prims[prim] > 1:
                c_errs.append(f"DUPLICATE_PRIMITIVE_PER_USER:{cid}:{prim}")

        # Strict primitive whitelist check
        pspec = PRIMITIVE_SPECS.get(prim)
        if pspec:
            if mode not in pspec["allowed_modes"]:
                c_errs.append(f"PRIMITIVE_MODE_MISMATCH:{cid}:{prim}!={mode}")
            if prim not in ("f2_cold_start_no_guess", "f3_procedural_clarify_and_route") and bool(case.get("requires_memory")) != bool(pspec["requires_memory"]):
                c_errs.append(f"PRIMITIVE_REQ_MEM_MISMATCH:{cid}:{prim}")

        # Checkpoint timestamp causality check (supports all realized intermediate checkpoints)
        ckpt_anchor = case.get("checkpoint_anchor", "StageA_End")
        if ckpt_anchor in snap_by_label:
            anchor_ts = snap_by_label[ckpt_anchor]["timestamp"]
        else:
            anchor_ts = stage_a_end_ts
        if anchor_ts and case["query_timestamp"] <= anchor_ts:
            c_errs.append(f"STAGE_B_BEFORE_CHECKPOINT:{cid}:{case['query_timestamp']}<={anchor_ts}")

        # Text cleanliness & modality check
        q_txt = (case.get("user_turn1") or "").strip()
        tpl = case.get("gold_intent_template")
        app_id = tpl.get("app") if isinstance(tpl, dict) else None
        allow_live = (
            app_id is None
            or "live" in str(app_id).lower()
            or (isinstance(tpl, dict) and tpl.get("sub_service") == "开直播")
            or case.get("primitive") in ("f3_procedural_clarify_and_route", "e4_stage_gain_generalize")
        )
        if not q_txt:
            c_errs.append(f"EMPTY_USER_TURN1:{cid}")
        elif modality == "semi_structured_3gpp_opt1":
            try:
                obj = json.loads(q_txt)
                missing_k = [k for k in REQUIRED_3GPP_OPT1_KEYS if k not in obj]
                extra_k = sorted(set(obj.keys()) - set(REQUIRED_3GPP_OPT1_KEYS))
                if missing_k:
                    c_errs.append(f"MISSING_3GPP_OPT1_KEYS:{cid}:{missing_k}")
                if extra_k:
                    c_errs.append(f"EXTRA_3GPP_OPT1_KEYS:{cid}:{extra_k}")
                for te in check_clean_text(" ".join(str(v) for v in obj.values()), allow_live_words=allow_live):
                    c_errs.append(f"PROBE_TEXT_GUARD:{cid}:{te}")
            except Exception:
                c_errs.append(f"INVALID_3GPP_OPT1_JSON:{cid}")
        else:
            for te in check_clean_text(q_txt, allow_live_words=allow_live):
                c_errs.append(f"PROBE_TEXT_GUARD:{cid}:{te}")

        spec = case.get("probe_spec") or {}
        explicit_slots = spec.get("explicit_slots") or {}
        explicit_str = json.dumps(explicit_slots, ensure_ascii=False)
        for tok in spec.get("forbidden_tokens") or []:
            if tok and len(tok) >= 2 and tok in q_txt and tok not in explicit_str:
                c_errs.append(f"HIDDEN_ANSWER_LEAK:{cid}:{tok}")
        for d_err in check_relative_date_consistency(q_txt, explicit_slots.get("day_word")):
            c_errs.append(f"DATE_WORD_CONFLICT:{cid}:{d_err}")
        if explicit_slots.get("forbid_exact_calendar_date"):
            cal_m = EXACT_CALENDAR_DATE_RE.search(q_txt)
            if cal_m:
                c_errs.append(f"F1_POS_LEAKED_EXACT_DATE:{cid}:{cal_m.group(0)}")

        # Intent template, MOS baseline, query_timestamp < start_time, and 3GPP Option 2 GT check
        if isinstance(tpl, dict):
            _validate_intent_template(cid, tpl, pkg, rule_engine, case["query_timestamp"], c_errs)
            if not case.get("gold_3gpp_intent"):
                c_errs.append(f"MISSING_GOLD_3GPP_OPTION2:{cid}")
            cap_plan = case.get("capability_plan")
            if cap_plan is not None:
                for ce in validate_capability_plan(cap_plan, cfg.get("capability_registry")):
                    c_errs.append(f"CAPABILITY_PLAN_INVALID:{cid}:{ce}")

        # Universal Stage B simulator spec & resolution consistency check (V4: ALL cases including I1.*)
        sim = case.get("user_simulator_spec")
        if not sim or not sim.get("reply_rule"):
            c_errs.append(f"MISSING_SIMULATOR_SPEC:{cid}")
        else:
            for te in check_clean_text(str(sim["reply_rule"]), allow_live_words=True):
                c_errs.append(f"SIM_RULE_TEXT_GUARD:{cid}:{te}")
            if mode.startswith(("I2.", "I3.")) and mode not in ("I3.5", "I2.6") and isinstance(tpl, dict) and isinstance(tpl.get("kqi"), dict):
                gold_res = tpl["kqi"].get("resolution")
                if gold_res is not None:
                    mentioned = {int(m) for m in RES_MENTION_RE.findall(str(sim["reply_rule"]))}
                    if mentioned and int(gold_res) not in mentioned:
                        c_errs.append(f"SIM_RULE_RES_CONFLICT:{cid}:rule={sorted(mentioned)}!=gold={gold_res}")

        if c_errs:
            failed_case_ids.append(cid)
            errors.extend(c_errs)

    return {
        "persona_id": uid,
        "partition": sample["partition"],
        "passed": len(errors) == 0,
        "ticket_ratio": round(ticket_ratio, 4),
        "stage_a_count": len(events),
        "stage_b_count": len(sample.get("stage_b_eval_cases") or []),
        "error_count": len(errors),
        "failed_case_ids": failed_case_ids,
        "errors": errors,
    }


def _check_window_arithmetic(
    cid: str,
    st: str | None,
    et: str | None,
    dur: Any,
    target_date: str | None,
    query_ts: str,
    errors: list[str],
) -> None:
    if not (st and et and dur is not None):
        return
    t1 = datetime.strptime(st, "%H:%M")
    t2 = datetime.strptime(et, "%H:%M")
    diff = int((t2 - t1).total_seconds() // 60)
    if diff < 0:
        diff += 1440
    if diff != int(dur):
        errors.append(f"TIME_ARITHMETIC_MISMATCH:{cid}:{st}-{et}!={dur}m")
    q_dt = datetime.strptime(query_ts, "%Y-%m-%d %H:%M:%S")
    td = target_date or q_dt.strftime("%Y-%m-%d")
    target_start_dt = datetime.strptime(f"{td} {st}:00", "%Y-%m-%d %H:%M:%S")
    if target_start_dt <= q_dt:
        errors.append(f"QUERY_AFTER_START_TIME:{cid}:q={query_ts}>=target={target_start_dt}")


def _validate_intent_template(
    cid: str,
    tpl: dict[str, Any],
    pkg_tier: str,
    rule_engine: BusinessRuleEngine,
    query_ts: str,
    errors: list[str],
) -> None:
    _check_window_arithmetic(
        cid, tpl.get("start_time"), tpl.get("end_time"), tpl.get("duration_min"), tpl.get("target_date"), query_ts, errors
    )

    baseline = rule_engine.package_baseline(pkg_tier)
    sub_intents = tpl.get("multi_intents") if isinstance(tpl.get("multi_intents"), list) else [tpl]
    for idx, sub in enumerate(sub_intents):
        if isinstance(tpl.get("multi_intents"), list):
            _check_window_arithmetic(
                f"{cid}[{idx}]",
                sub.get("start_time"),
                sub.get("end_time"),
                sub.get("duration_min"),
                sub.get("target_date") or tpl.get("target_date"),
                query_ts,
                errors,
            )
        app_id = sub.get("app")
        biz_id = sub.get("business_id") or (rule_engine.resolve_business_id(app_id, sub.get("sub_service")) if app_id else None)
        kqi = sub.get("kqi")
        if biz_id and isinstance(kqi, dict):
            for ke in rule_engine.validate_kqi(biz_id, kqi, sub_service=sub.get("sub_service")):
                errors.append(f"KQI_INVALID:{cid}[{idx}]:{ke}")
            mos = rule_engine.evaluate_mos(kqi, biz_id)
            if mos is not None and mos < baseline - 0.05:
                errors.append(f"GOLD_MOS_BELOW_BASELINE:{cid}[{idx}]:{mos:.2f}<{baseline:.2f}")


def run_heterogeneous_llm_audit(
    samples: list[dict[str, Any]],
    cfg: dict[str, Any],
    client: Any | None,
) -> dict[str, Any]:
    """Audit a configured percentage (default 20%) of Stage B cases via heterogeneous judge model."""
    rate = float(cfg["qc"]["llm_audit_sample_rate"])
    min_score = float(cfg["qc"]["llm_audit_min_score"])
    if client is None or not cfg["llm"]["enabled"] or rate <= 0.0:
        return {"enabled": False, "sampled_count": 0, "passed_count": 0, "avg_score": None, "details": []}

    all_pairs = [(s, c) for s in samples for c in s["stage_b_eval_cases"] if c.get("user_turn1")]
    if not all_pairs:
        return {"enabled": True, "sampled_count": 0, "passed_count": 0, "avg_score": None, "details": []}

    rng = random.Random(int(cfg["seed"]) + 99)
    k = max(1, int(round(len(all_pairs) * rate)))
    chosen_pairs = rng.sample(all_pairs, min(k, len(all_pairs)))
    judge_model = cfg["llm"]["judge_model"]

    def _compact_mem_ctx(sample: dict[str, Any]) -> dict[str, Any]:
        st = sample["final_gold_memory_state"]
        return {
            "package_tier": sample["profile"]["package_cn"],
            "active_preferences": list(st["semantic_memory"]["preferences"].values()),
            "private_aliases": st["semantic_memory"]["expressions"],
            "procedural_strategies": [
                {"strategy_id": p["strategy_id"], "trigger": p["trigger_condition"], "forbidden_boundary": p["forbidden_boundary"]}
                for p in st["procedural_memory"]
            ],
            "notable_episodic_records": [
                {"ep_id": e["ep_id"], "time": e["occurred_at"], "app": e["app"], "sub_service": e["sub_service"], "run_status": e["run_status"], "executed": e["executed"]}
                for e in st["episodic_memory"]
                if e["run_status"] in ("stalling", "not_executed_consult") or e["carrier"] == "dialogue"
            ][-8:],
        }

    reqs = [
        {
            "model": judge_model,
            "system": SEMANTIC_AUDIT_SYSTEM,
            "user": json.dumps(
                {
                    "case_id": c["case_id"],
                    "primary_tag": c["primary_tag"],
                    "polarity": c["polarity"],
                    "requires_memory": c["requires_memory"],
                    "input_modality": c.get("input_modality", "natural_language"),
                    "frequency_band": c.get("frequency_band"),
                    "expression_tags": c.get("expression_tags"),
                    "expected_interaction_mode": c["expected_interaction_mode"],
                    "user_turn1": c["user_turn1"],
                    "simulator_reply_rule": (c.get("user_simulator_spec") or {}).get("reply_rule"),
                    "expression_guidance": c["probe_spec"].get("expression_guidance"),
                    "hidden_slots": c["probe_spec"].get("hidden_slots"),
                    "gold_intent_template": c["gold_intent_template"],
                    "stage_a_memory_context": _compact_mem_ctx(s),
                },
                ensure_ascii=False,
            ),
            "max_tokens": 420,
            "temperature": 0.1,
            "tag": f"audit_v321:{c['case_id']}",
        }
        for s, c in chosen_pairs
    ]
    resps = client.batch_call_json(reqs)
    details: list[dict[str, Any]] = []
    scores: list[float] = []
    passed_cnt = 0
    for (_, c), r in zip(chosen_pairs, resps):
        overall = float(r.get("overall_score") or 0.0)
        ok = bool(r.get("passed")) and overall >= min_score
        if ok:
            passed_cnt += 1
        scores.append(overall)
        details.append({
            "case_id": c["case_id"],
            "overall_score": round(overall, 2),
            "clarity": r.get("clarity"),
            "naturalness": r.get("naturalness"),
            "anti_leakage": r.get("anti_leakage"),
            "alignment": r.get("alignment"),
            "passed": ok,
            "issues": r.get("issues") or [],
        })

    # Stage A Text-to-Gold Faithfulness Audit (sample 1-2 users)
    faith_users = rng.sample(samples, min(max(1, len(samples) // 3), len(samples)))
    faith_reqs = [
        {
            "model": judge_model,
            "system": STAGE_A_FAITHFULNESS_SYSTEM,
            "user": json.dumps(
                {
                    "persona_id": s["persona_id"],
                    "stage_a_raw_dialogues": [
                        {"node_id": e["node_id"], "timestamp": e["timestamp"], "venue": e["venue"], "turns": e["dialogue_turns"]}
                        for e in s["stage_a_events"] if e["carrier"] == "dialogue"
                    ],
                    "stage_a_ticket_summary": [
                        {
                            "node_id": e["node_id"],
                            "timestamp": e["timestamp"],
                            "app": e["ticket_payload"]["app_id"],
                            "cell": e["ticket_payload"]["cell_id"],
                            "dur": e["ticket_payload"]["duration_min"],
                            "signal_quality": e["ticket_payload"].get("signal_quality") or e["ticket_payload"].get("rat_type"),
                            "rtt_ms": e["ticket_payload"]["rtt_ms"],
                            "loss_ratio": e["ticket_payload"]["loss_ratio"],
                            "stalling_s": e["ticket_payload"]["stalling_duration_s"],
                        }
                        for e in s["stage_a_events"] if e["carrier"] == "ticket"
                    ],
                    "final_gold_memory_state": {
                        "cell_venue_bindings": s["final_gold_memory_state"].get("cell_venue_bindings"),
                        "semantic_memory": s["final_gold_memory_state"]["semantic_memory"],
                        "procedural_memory": s["final_gold_memory_state"]["procedural_memory"],
                    },
                },
                ensure_ascii=False,
            ),
            "max_tokens": 900,
            "temperature": 0.1,
            "tag": f"faith_v41:{s['persona_id']}",
        }
        for s in faith_users
    ]
    faith_resps = client.batch_call_json(faith_reqs)
    faith_details = [
        {
            "persona_id": s["persona_id"],
            "overall_score": round(float(r.get("overall_score") or 0.0), 2),
            "derivable_score": r.get("derivable_score"),
            "completeness_score": r.get("completeness_score"),
            "passed": bool(r.get("passed")) and float(r.get("overall_score") or 0.0) >= min_score,
            "issues": r.get("issues") or [],
        }
        for s, r in zip(faith_users, faith_resps)
    ]

    return {
        "enabled": True,
        "judge_model": judge_model,
        "sampled_count": len(chosen_pairs),
        "passed_count": passed_cnt,
        "pass_rate": round(passed_cnt / max(len(chosen_pairs), 1), 4),
        "avg_score": round(sum(scores) / max(len(scores), 1), 2),
        "details": details,
        "stage_a_faithfulness_audit": faith_details,
    }


def compute_three_granularity_stats(
    samples: list[dict[str, Any]],
    registry: dict[str, Any],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Compute 3-granularity audit: (1) dimension coverage & gaps, (2) session & modality structure, (3) storyline & isolation."""
    enabled_dims = [
        d for d in registry["minimal_dimensions"]
        if d.get("enabled", True) and d.get("evaluatable_in_stage_b", True)
    ]
    all_cases = [c for s in samples for c in s["stage_b_eval_cases"]]
    total_sessions = max(len(all_cases), 1)

    dim_matrix: dict[str, dict[str, Any]] = {}
    for d in enabled_dims:
        dim_matrix[d["code"]] = {
            "code": d["code"], "name": d["name"], "module": d["module"],
            "cross_cutting": False,
            "primary_pos": 0, "primary_neg": 0, "primary_total": 0, "expanded_total": 0,
        }
    for d in registry["minimal_dimensions"]:
        if d.get("enabled", True) and d.get("cross_cutting_capability"):
            pos_ret = sum(1 for c in all_cases if c.get("requires_memory"))
            neg_ret = sum(1 for c in all_cases if not c.get("requires_memory"))
            dim_matrix[d["code"]] = {
                "code": d["code"], "name": d["name"], "module": d["module"],
                "cross_cutting": True,
                "primary_pos": 0, "primary_neg": 0, "primary_total": 0,
                "retrieval_pos_count": pos_ret,
                "retrieval_neg_count": neg_ret,
                "expanded_total": pos_ret + neg_ret,
            }
    for c in all_cases:
        pt = c["primary_tag"]
        if pt in dim_matrix and not dim_matrix[pt].get("cross_cutting"):
            dim_matrix[pt]["primary_total"] += 1
            if c["polarity"] == "positive":
                dim_matrix[pt]["primary_pos"] += 1
            else:
                dim_matrix[pt]["primary_neg"] += 1
        for tag in [pt] + list(c.get("secondary_tags") or []):
            if tag in dim_matrix and not dim_matrix[tag].get("cross_cutting"):
                dim_matrix[tag]["expanded_total"] += 1

    gaps: list[dict[str, Any]] = []
    for code, row in dim_matrix.items():
        if row.get("cross_cutting"):
            if row.get("retrieval_pos_count", 0) == 0:
                gaps.append({"code": code, "polarity": "positive", "reason": "zero_retrieval_positive"})
            continue
        if row["primary_pos"] == 0:
            gaps.append({"code": code, "polarity": "positive", "reason": "zero_primary_positive"})
        if row["primary_neg"] == 0:
            gaps.append({"code": code, "polarity": "negative", "reason": "zero_primary_negative"})

    mode_counts: dict[str, int] = {}
    complexity_by_split: dict[str, dict[str, int]] = {}
    mod_counts: dict[str, int] = {}
    freq_counts: dict[str, int] = {}
    for c in all_cases:
        m = c["expected_interaction_mode"]
        mode_counts[m] = mode_counts.get(m, 0) + 1
        sp = c["partition"]
        complexity_by_split.setdefault(sp, {"rule": 0, "small_model": 0, "large_model": 0})
        complexity_by_split[sp][c["complexity_tier"]] += 1
        im = c.get("input_modality", "natural_language")
        mod_counts[im] = mod_counts.get(im, 0) + 1
        fb = c.get("frequency_band", "cold_start")
        freq_counts[fb] = freq_counts.get(fb, 0) + 1

    actual_ratios = {
        "requires_memory_ratio": round(sum(1 for c in all_cases if c["requires_memory"]) / total_sessions, 4),
        "positive_ratio": round(sum(1 for c in all_cases if c["polarity"] == "positive") / total_sessions, 4),
        "composite_ratio": round(sum(1 for c in all_cases if c["is_composite"]) / total_sessions, 4),
        "semi_structured_3gpp_opt1_ratio": round(mod_counts.get("semi_structured_3gpp_opt1", 0) / total_sessions, 4),
        "natural_language_ratio": round(mod_counts.get("natural_language", 0) / total_sessions, 4),
    }

    split_users: dict[str, set[str]] = {}
    seed_ids: set[str] = set()
    ticket_ratios: list[float] = []
    stage_a_dlgs_total = 0
    stage_a_semi_total = 0
    for s in samples:
        split_users.setdefault(s["partition"], set()).add(s["source_seed_id"])
        seed_ids.add(s["source_seed_id"])
        evs = s["stage_a_events"]
        ticket_ratios.append(sum(1 for e in evs if e["carrier"] == "ticket") / max(len(evs), 1))
        for e in evs:
            if e["carrier"] == "dialogue":
                stage_a_dlgs_total += 1
                if e.get("input_modality") == "semi_structured_3gpp_opt1":
                    stage_a_semi_total += 1

    overlap_errors: list[str] = []
    sp_names = list(split_users.keys())
    for i in range(len(sp_names)):
        for j in range(i + 1, len(sp_names)):
            inter = split_users[sp_names[i]] & split_users[sp_names[j]]
            if inter:
                overlap_errors.append(f"SPLIT_OVERLAP:{sp_names[i]}&{sp_names[j]}={sorted(inter)}")

    return {
        "granularity_1_dimensions": {
            "enabled_count": len(enabled_dims),
            "matrix": list(dim_matrix.values()),
            "gaps": gaps,
        },
        "granularity_2_sessions": {
            "total_unique_sessions": len(all_cases),
            "actual_ratios": actual_ratios,
            "target_ratios": {
                "requires_memory_ratio": cfg["ratios"]["requires_memory_ratio"],
                "positive_ratio": cfg["ratios"]["positive_ratio"],
                "composite_ratio": cfg["ratios"]["composite_ratio"],
                "semi_structured_3gpp_opt1_ratio": cfg["ratios"]["input_modality_probs"]["semi_structured_3gpp_opt1"],
                "natural_language_ratio": cfg["ratios"]["input_modality_probs"]["natural_language"],
            },
            "input_modality_counts": mod_counts,
            "frequency_band_counts": freq_counts,
            "complexity_by_split": complexity_by_split,
            "target_complexity_by_split": cfg["ratios"]["complexity_targets"],
            "interaction_mode_counts": mode_counts,
            "covered_modes_count": len(mode_counts),
            "total_registry_modes": len(registry.get("interaction_modes") or []),
        },
        "granularity_3_storylines": {
            "total_unique_personas": len(samples),
            "unique_seed_ids": len(seed_ids),
            "split_user_counts": {k: len(v) for k, v in split_users.items()},
            "e4_user_count": sum(1 for s in samples if s.get("e4_enabled")),
            "avg_ticket_ratio": round(sum(ticket_ratios) / max(len(ticket_ratios), 1), 4),
            "min_ticket_ratio": round(min(ticket_ratios, default=0.0), 4),
            "stage_a_semi_structured_ratio": round(stage_a_semi_total / max(stage_a_dlgs_total, 1), 4),
            "split_zero_overlap": len(overlap_errors) == 0,
            "overlap_errors": overlap_errors,
        },
    }


def verify_exported_dual_view_isolation(run_dir: Path) -> list[str]:
    """Reload serialized agent_inputs JSONL from disk and assert zero ground-truth key leakage."""
    errors: list[str] = []
    agent_dir = run_dir / "agent_inputs"
    seen_users: dict[str, str] = {}
    for jf in sorted(agent_dir.glob("*.jsonl")):
        split = jf.stem
        for line_no, line in enumerate(jf.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            obj = json.loads(line)
            uid = obj.get("persona_id")
            if uid in seen_users:
                errors.append(f"RELOAD_USER_OVERLAP:{uid} in {seen_users[uid]} & {split}")
            seen_users[uid] = split
            _scan_forbidden_keys(obj, f"{jf.name}:L{line_no}", errors)
    return errors


def _scan_forbidden_keys(node: Any, path: str, errors: list[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k in FORBIDDEN_AGENT_VIEW_KEYS:
                if k == "role" and ".dialogue_turns[" in path and v in ("user", "assistant"):
                    continue
                errors.append(f"AGENT_VIEW_LEAK:{path}.{k}")
            _scan_forbidden_keys(v, f"{path}.{k}", errors)
    elif isinstance(node, list):
        for i, item in enumerate(node):
            _scan_forbidden_keys(item, f"{path}[{i}]", errors)
