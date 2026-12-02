"""Direct structured-spec LLM surface realization + >0.88 cosine dedup resampling (zero silent fallback)."""

from __future__ import annotations

import json
import logging
from typing import Any

from src.pipeline.llm_client import DashScopeClient, cosine_similarity
from src.pipeline.prompts.dialogue_prompts import STAGE_A_DIALOGUE_SYSTEM, STAGE_B_PROBE_SYSTEM

logger = logging.getLogger(__name__)

BANNED_USER_JARGON = ("46000", "mos", "kqi", "rtt_ms", "loss_ratio", "p1", "p2", "p3", "p4", "p5", "slot")


def _validate_dialogue_turns(turns: Any, expected_count: int) -> list[str]:
    issues: list[str] = []
    if not isinstance(turns, list) or len(turns) != expected_count:
        return [f"expected {expected_count} turns, got {len(turns) if isinstance(turns, list) else type(turns).__name__}"]
    for i, t in enumerate(turns):
        expected_role = "user" if i % 2 == 0 else "assistant"
        if not isinstance(t, dict) or t.get("role") != expected_role or not str(t.get("content", "")).strip():
            issues.append(f"turn {i} invalid role/empty content")
            continue
        low = str(t["content"]).lower()
        if "46000" in low:
            issues.append(f"turn {i} leaked cell_id 46000")
        if expected_role == "user" and any(j in low for j in ("mos", "kqi", "rtt_ms", "loss_ratio")):
            issues.append(f"turn {i} user message leaked internal jargon")
    return issues


def _validate_probe_text(user_turn1: str, probe_spec: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    txt = (user_turn1 or "").strip()
    if len(txt) < 6:
        return ["user_turn1 too short or empty"]
    low = txt.lower()
    if "46000" in low:
        issues.append("leaked cell_id 46000")
    for jargon in ("mos", "kqi", "rtt_ms", "loss_ratio", "kbps"):
        if jargon in low:
            issues.append(f"leaked internal jargon: {jargon}")
    explicit_str = json.dumps(probe_spec.get("explicit_slots") or {}, ensure_ascii=False)
    for tok in probe_spec.get("forbidden_tokens") or []:
        if tok and len(tok) >= 2 and tok in txt and tok not in explicit_str:
            issues.append(f"leaked forbidden token: {tok}")
    return issues


def realize_samples_with_llm(
    samples: list[dict[str, Any]],
    cfg: dict[str, Any],
    client: DashScopeClient,
    registry: dict[str, Any],
) -> dict[str, Any]:
    """Generate all Stage A dialogues and Stage B probes concurrently via LLM, then run >0.88 cosine dedup."""
    model = cfg["llm"]["generator_model"]
    max_retries = int(cfg["llm"].get("max_retries", 3))
    style_rules = [r["detail"] for r in registry.get("style_rules") or []][:4]
    telemetry = {
        "dialogues_generated": 0,
        "dialogues_failed": 0,
        "probes_generated": 0,
        "probes_failed": 0,
        "feedback_retries": 0,
        "dedup_collisions": 0,
        "dedup_resamples": 0,
    }

    # 1) Batch-generate Stage A dialogues
    dlg_jobs: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    for s in samples:
        p = s["profile"]
        for ev in s["stage_a_events"]:
            if ev["carrier"] != "dialogue":
                continue
            payload = {
                "persona_style": p["speaking_style"],
                "verbal_habits": p["verbal_habits"],
                "forbidden_phrases": p["forbidden_phrases"],
                "archetype": p["archetype"],
                "role": ev["role"],
                "venue": ev["venue"],
                "event_spec": ev["dialogue_spec"],
                "style_rules": style_rules,
            }
            dlg_jobs.append((s, ev, payload))

    batch_reqs = [
        {"model": model, "system": STAGE_A_DIALOGUE_SYSTEM, "user": json.dumps(pl, ensure_ascii=False), "max_tokens": 700, "tag": ev["node_id"]}
        for _, ev, pl in dlg_jobs
    ]
    responses = client.batch_call_json(batch_reqs)
    for (s, ev, pl), res in zip(dlg_jobs, responses):
        tc = int(ev["dialogue_spec"].get("turn_count", 2))
        turns = res.get("turns")
        issues = _validate_dialogue_turns(turns, tc)
        attempt = 0
        while issues and attempt < max_retries:
            attempt += 1
            telemetry["feedback_retries"] += 1
            retry_pl = {**pl, "previous_errors_to_fix": issues}
            res = client.call_json_sync(
                model=model,
                system=STAGE_A_DIALOGUE_SYSTEM,
                user=json.dumps(retry_pl, ensure_ascii=False),
                max_tokens=700,
                temperature=min(0.95, float(cfg["llm"]["temperature"]) + 0.1 * attempt),
                tag=f"{ev['node_id']}:retry{attempt}",
                bypass_cache=True,
            )
            turns = res.get("turns")
            issues = _validate_dialogue_turns(turns, tc)
        if not issues:
            ev["dialogue_turns"] = [{"role": t["role"], "content": str(t["content"]).strip()} for t in turns]
            telemetry["dialogues_generated"] += 1
        else:
            ev["dialogue_turns"] = []
            ev["generation_error"] = "; ".join(issues)
            telemetry["dialogues_failed"] += 1
            logger.error("Dialogue generation failed after retries (%s): %s", ev["node_id"], issues)

    # 2) Batch-generate Stage B probes
    probe_jobs: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    for s in samples:
        p = s["profile"]
        for case in s["stage_b_eval_cases"]:
            payload = {
                "case_id": case["case_id"],
                "archetype": p["archetype"],
                "persona_style": p["speaking_style"],
                "verbal_habits": p["verbal_habits"],
                "forbidden_phrases": p["forbidden_phrases"],
                "primary_tag": case["primary_tag"],
                "polarity": case["polarity"],
                "expected_interaction_mode": case["expected_interaction_mode"],
                "probe_spec": case["probe_spec"],
                "style_rules": style_rules,
            }
            probe_jobs.append((s, case, payload))

    probe_reqs = [
        {"model": model, "system": STAGE_B_PROBE_SYSTEM, "user": json.dumps(pl, ensure_ascii=False), "max_tokens": 500, "tag": case["case_id"]}
        for _, case, pl in probe_jobs
    ]
    probe_resps = client.batch_call_json(probe_reqs)
    for (s, case, pl), res in zip(probe_jobs, probe_resps):
        q_text = str(res.get("user_turn1") or "").strip()
        sim_rule = str(res.get("simulator_reply_rule") or "").strip()
        issues = _validate_probe_text(q_text, case["probe_spec"])
        attempt = 0
        while issues and attempt < max_retries:
            attempt += 1
            telemetry["feedback_retries"] += 1
            retry_pl = {**pl, "previous_errors_to_fix": issues}
            res = client.call_json_sync(
                model=model,
                system=STAGE_B_PROBE_SYSTEM,
                user=json.dumps(retry_pl, ensure_ascii=False),
                max_tokens=500,
                temperature=min(0.95, float(cfg["llm"]["temperature"]) + 0.1 * attempt),
                tag=f"{case['case_id']}:retry{attempt}",
                bypass_cache=True,
            )
            q_text = str(res.get("user_turn1") or "").strip()
            sim_rule = str(res.get("simulator_reply_rule") or "").strip()
            issues = _validate_probe_text(q_text, case["probe_spec"])

        if not issues:
            case["user_turn1"] = q_text
            if case.get("user_simulator_spec"):
                case["user_simulator_spec"]["reply_rule"] = sim_rule or case["user_simulator_spec"]["persona_behavior"]
            telemetry["probes_generated"] += 1
        else:
            case["user_turn1"] = ""
            case["generation_error"] = "; ".join(issues)
            telemetry["probes_failed"] += 1
            logger.error("Probe generation failed after retries (%s): %s", case["case_id"], issues)

    # 3) Intra-dimension semantic dedup (cosine > threshold -> automatic resample!)
    _dedup_probes_with_embeddings(samples, cfg, client, telemetry)
    return telemetry


def _dedup_probes_with_embeddings(
    samples: list[dict[str, Any]],
    cfg: dict[str, Any],
    client: DashScopeClient,
    telemetry: dict[str, Any],
) -> None:
    threshold = float(cfg["qc"]["cosine_dedup_threshold"])
    max_resamples = int(cfg["qc"]["max_dedup_resamples"])
    model = cfg["llm"]["generator_model"]

    all_cases = [
        (s, c) for s in samples for c in s["stage_b_eval_cases"] if c.get("user_turn1")
    ]
    if len(all_cases) < 2:
        return

    vectors = client.embed_texts([c["user_turn1"] for _, c in all_cases])
    kept_by_group: dict[str, list[tuple[str, list[float]]]] = {}

    for (s, case), vec in zip(all_cases, vectors):
        group_key = f"{case['primary_tag']}|{case['polarity']}"
        existing = kept_by_group.setdefault(group_key, [])
        max_sim = max((cosine_similarity(vec, ev) for _, ev in existing), default=0.0)
        case["max_intra_group_cosine"] = round(max_sim, 4)

        tries = 0
        while max_sim > threshold and tries < max_resamples:
            tries += 1
            telemetry["dedup_collisions"] += 1
            telemetry["dedup_resamples"] += 1
            p = s["profile"]
            avoid_examples = [txt for txt, _ in existing[-3:]]
            retry_pl = {
                "case_id": case["case_id"],
                "archetype": p["archetype"],
                "persona_style": p["speaking_style"],
                "probe_spec": case["probe_spec"],
                "diversity_requirement": f"请彻底换一种口语句式与切入角度重写，严禁与以下同组问句相似：{avoid_examples}",
            }
            res = client.call_json_sync(
                model=model,
                system=STAGE_B_PROBE_SYSTEM,
                user=json.dumps(retry_pl, ensure_ascii=False),
                max_tokens=500,
                temperature=min(0.95, float(cfg["llm"]["temperature"]) + 0.12 * tries),
                tag=f"{case['case_id']}:dedup{tries}",
                bypass_cache=True,
            )
            cand_q = str(res.get("user_turn1") or "").strip()
            if not _validate_probe_text(cand_q, case["probe_spec"]):
                cand_vec = client.embed_texts([cand_q])[0]
                new_sim = max((cosine_similarity(cand_vec, ev) for _, ev in existing), default=0.0)
                if new_sim < max_sim:
                    case["user_turn1"] = cand_q
                    vec = cand_vec
                    max_sim = new_sim
                    case["max_intra_group_cosine"] = round(max_sim, 4)
        existing.append((case["user_turn1"], vec))
