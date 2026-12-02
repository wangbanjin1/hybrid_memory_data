"""Two-stage automated QC gate (100% deterministic + reload isolation + 20% heterogeneous LLM audit)."""

from __future__ import annotations

import json
import logging
import random
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.memory_state_machine import (
    DIALOGUE_MANDATORY_ROLES,
    NOISE_ROLES,
    apply_node_to_memory,
    init_cold_memory_state,
)
from src.pipeline.prompts.audit_prompts import SEMANTIC_AUDIT_SYSTEM
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)

FORBIDDEN_AGENT_VIEW_KEYS = {
    "role",
    "coop_mode",
    "scope",
    "kpi",
    "passive_degradation",
    "memory_events",
    "gold_semantic_count",
    "gold_superseded_count",
    "gold_procedural_count",
    "gold_intent_template",
    "user_simulator_spec",
    "hidden_slots",
    "final_gold_memory_state",
    "multi_point_snapshots",
}


def validate_sample_deterministic(
    sample: dict[str, Any],
    cfg: dict[str, Any],
    rule_engine: BusinessRuleEngine,
) -> dict[str, Any]:
    """Run all 100% deterministic hard checks on one user sample."""
    errors: list[str] = []
    uid = sample["persona_id"]
    events = sample["stage_a_events"]
    n_min = int(cfg["memory"]["n_min_promote"])
    min_ticket_ratio = float(cfg["ratios"]["ticket_ratio_min"])
    venues = set((sample["profile"].get("location_mapping_hidden") or {}).values())

    # 1) Ticket ratio lower bound
    n_ticket = sum(1 for e in events if e["carrier"] == "ticket")
    ticket_ratio = n_ticket / max(len(events), 1)
    if ticket_ratio < min_ticket_ratio:
        errors.append(f"G4.1_TICKET_RATIO_LOW:{ticket_ratio:.2%}<{min_ticket_ratio:.0%}")

    # 2) Chronological monotonicity + carrier legality + physical location isolation + jargon guard
    prev_ts = ""
    for e in events:
        if prev_ts and e["timestamp"] < prev_ts:
            errors.append(f"NON_MONOTONIC_STAGE_A:{e['node_id']}")
        prev_ts = e["timestamp"]
        if e["role"] in DIALOGUE_MANDATORY_ROLES and e["carrier"] != "dialogue":
            errors.append(f"CARRIER_VIOLATION:{e['node_id']}:{e['role']}")
        if e["carrier"] == "ticket":
            payload_str = json.dumps(e.get("ticket_payload") or {}, ensure_ascii=False)
            if any(v and v in payload_str for v in venues):
                errors.append(f"U6.2_VENUE_LEAK_IN_TICKET:{e['node_id']}")
        else:
            turns = e.get("dialogue_turns") or []
            if not turns:
                errors.append(f"EMPTY_DIALOGUE_TURNS:{e['node_id']}")
            turns_str = json.dumps(turns, ensure_ascii=False)
            if "46000" in turns_str:
                errors.append(f"U6.2_CELL_LEAK_IN_DIALOGUE:{e['node_id']}")
            for t in turns:
                if t.get("role") == "user":
                    low = str(t.get("content", "")).lower()
                    if any(j in low for j in ("mos", "kqi", "rtt_ms", "loss_ratio")):
                        errors.append(f"USER_JARGON_LEAK_STAGE_A:{e['node_id']}")

    # 3) Noise invariance on semantic & procedural memory
    state = init_cold_memory_state()
    for e in events:
        after, _ = apply_node_to_memory(state, e, n_min=n_min)
        if e["role"] in NOISE_ROLES:
            if state["semantic_memory"] != after["semantic_memory"]:
                errors.append(f"U8.5_NOISE_POLLUTED_SEMANTIC:{e['node_id']}")
            if state["procedural_memory"] != after["procedural_memory"]:
                errors.append(f"U8.5_NOISE_POLLUTED_PROCEDURAL:{e['node_id']}")
        state = after

    # 4) E4 dual-stage snapshot check
    if sample.get("e4_enabled"):
        labels = {s["checkpoint_label"] for s in sample.get("multi_point_snapshots") or []}
        if "Stage1_Freeze" not in labels or "StageA_End" not in labels:
            errors.append(f"E4_MISSING_STAGE_SNAPSHOTS:{sorted(labels)}")

    # 5) Stage B case checks: timestamp, time arithmetic, KQI/MOS validity, anti-leakage, simulator spec
    stage_a_end_ts = events[-1]["timestamp"] if events else ""
    failed_case_ids: list[str] = []
    for case in sample.get("stage_b_eval_cases") or []:
        cid = case["case_id"]
        c_errs: list[str] = []
        q_txt = (case.get("user_turn1") or "").strip()
        if not q_txt:
            c_errs.append(f"EMPTY_USER_TURN1:{cid}")
        if stage_a_end_ts and case["query_timestamp"] <= stage_a_end_ts:
            c_errs.append(f"STAGE_B_BEFORE_STAGE_A:{cid}")
        low_q = q_txt.lower()
        if "46000" in low_q or any(j in low_q for j in ("mos", "kqi", "rtt_ms", "loss_ratio")):
            c_errs.append(f"USER_JARGON_LEAK_PROBE:{cid}")

        spec = case.get("probe_spec") or {}
        explicit_str = json.dumps(spec.get("explicit_slots") or {}, ensure_ascii=False)
        for tok in spec.get("forbidden_tokens") or []:
            if tok and len(tok) >= 2 and tok in q_txt and tok not in explicit_str:
                c_errs.append(f"HIDDEN_ANSWER_LEAK:{cid}:{tok}")

        tpl = case.get("gold_intent_template")
        if isinstance(tpl, dict):
            _validate_intent_template(cid, tpl, sample["profile"]["package_tier"], rule_engine, c_errs)

        if case.get("expected_interaction_mode", "").startswith(("I2.", "I3.")):
            sim = case.get("user_simulator_spec")
            if not sim or not sim.get("reply_rule"):
                c_errs.append(f"MISSING_SIMULATOR_SPEC:{cid}")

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


def _validate_intent_template(
    cid: str,
    tpl: dict[str, Any],
    pkg_tier: str,
    rule_engine: BusinessRuleEngine,
    errors: list[str],
) -> None:
    st, et, dur = tpl.get("start_time"), tpl.get("end_time"), tpl.get("duration_min")
    if st and et and dur is not None:
        t1 = datetime.strptime(st, "%H:%M")
        t2 = datetime.strptime(et, "%H:%M")
        diff = int((t2 - t1).total_seconds() // 60)
        if diff < 0:
            diff += 1440
        if diff != int(dur):
            errors.append(f"TIME_ARITHMETIC_MISMATCH:{cid}:{st}-{et}!={dur}m")

    sub_intents = tpl.get("multi_intents") if isinstance(tpl.get("multi_intents"), list) else [tpl]
    for idx, sub in enumerate(sub_intents):
        app_id = sub.get("app")
        biz_id = sub.get("business_id") or (rule_engine.resolve_business_id(app_id, sub.get("sub_service")) if app_id else None)
        kqi = sub.get("kqi")
        if biz_id and isinstance(kqi, dict):
            k_errs = rule_engine.validate_kqi(biz_id, kqi)
            for ke in k_errs:
                errors.append(f"KQI_INVALID:{cid}[{idx}]:{ke}")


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
                    "expected_interaction_mode": c["expected_interaction_mode"],
                    "user_turn1": c["user_turn1"],
                    "expression_guidance": c["probe_spec"].get("expression_guidance"),
                    "hidden_slots": c["probe_spec"].get("hidden_slots"),
                    "gold_intent_template": c["gold_intent_template"],
                    "stage_a_memory_context": _compact_mem_ctx(s),
                },
                ensure_ascii=False,
            ),
            "max_tokens": 350,
            "temperature": 0.1,
            "tag": f"audit:{c['case_id']}",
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
    return {
        "enabled": True,
        "judge_model": judge_model,
        "sampled_count": len(chosen_pairs),
        "passed_count": passed_cnt,
        "pass_rate": round(passed_cnt / max(len(chosen_pairs), 1), 4),
        "avg_score": round(sum(scores) / max(len(scores), 1), 2),
        "details": details,
    }


def compute_three_granularity_stats(
    samples: list[dict[str, Any]],
    registry: dict[str, Any],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Compute 3-granularity audit: (1) dimension coverage & gaps, (2) session structure, (3) storyline & isolation."""
    enabled_dims = [
        d for d in registry["minimal_dimensions"]
        if d.get("enabled", True) and d.get("evaluatable_in_stage_b", True)
    ]
    all_cases = [c for s in samples for c in s["stage_b_eval_cases"]]
    total_sessions = max(len(all_cases), 1)

    # Granularity 1: Dimension coverage (primary vs expanded, pos vs neg)
    dim_matrix: dict[str, dict[str, Any]] = {}
    for d in enabled_dims:
        dim_matrix[d["code"]] = {
            "code": d["code"],
            "name": d["name"],
            "module": d["module"],
            "primary_pos": 0,
            "primary_neg": 0,
            "primary_total": 0,
            "expanded_total": 0,
        }
    for c in all_cases:
        pt = c["primary_tag"]
        if pt in dim_matrix:
            dim_matrix[pt]["primary_total"] += 1
            if c["polarity"] == "positive":
                dim_matrix[pt]["primary_pos"] += 1
            else:
                dim_matrix[pt]["primary_neg"] += 1
        for tag in [pt] + list(c.get("secondary_tags") or []):
            if tag in dim_matrix:
                dim_matrix[tag]["expanded_total"] += 1

    gaps: list[dict[str, Any]] = []
    for code, row in dim_matrix.items():
        if row["primary_pos"] == 0:
            gaps.append({"code": code, "polarity": "positive", "reason": "zero_primary_positive"})
        if row["primary_neg"] == 0:
            gaps.append({"code": code, "polarity": "negative", "reason": "zero_primary_negative"})

    # Granularity 2: Session structure (unique sessions, ratios, complexity, 21 modes)
    mode_counts: dict[str, int] = {}
    complexity_by_split: dict[str, dict[str, int]] = {}
    for c in all_cases:
        m = c["expected_interaction_mode"]
        mode_counts[m] = mode_counts.get(m, 0) + 1
        sp = c["partition"]
        complexity_by_split.setdefault(sp, {"rule": 0, "small_model": 0, "large_model": 0})
        complexity_by_split[sp][c["complexity_tier"]] += 1

    actual_ratios = {
        "requires_memory_ratio": round(sum(1 for c in all_cases if c["requires_memory"]) / total_sessions, 4),
        "positive_ratio": round(sum(1 for c in all_cases if c["polarity"] == "positive") / total_sessions, 4),
        "composite_ratio": round(sum(1 for c in all_cases if c["is_composite"]) / total_sessions, 4),
    }

    # Granularity 3: Storyline & split isolation (unique personas, zero overlap across splits)
    split_users: dict[str, set[str]] = {}
    seed_ids: set[str] = set()
    ticket_ratios: list[float] = []
    for s in samples:
        split_users.setdefault(s["partition"], set()).add(s["source_seed_id"])
        seed_ids.add(s["source_seed_id"])
        evs = s["stage_a_events"]
        ticket_ratios.append(sum(1 for e in evs if e["carrier"] == "ticket") / max(len(evs), 1))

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
            },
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
