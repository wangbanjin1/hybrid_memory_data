"""Dual-agent isolated Stage A dialogue generator + 2-modality Stage B generator + dual-level cosine dedup (V3.2)."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from src.pipeline.llm_client import DashScopeClient, cosine_similarity
from src.pipeline.prompts.dialogue_prompts import (
    STAGE_A_AGENT_TURN_SYSTEM,
    STAGE_A_SEMI_STRUCTURED_TURN_SYSTEM,
    STAGE_A_USER_TURN_SYSTEM,
    STAGE_B_PROBE_SYSTEM,
)

logger = logging.getLogger(__name__)

# V3.2 allows clean game_solving required RTT (ms/毫秒) & optional Mbps/秒, while blocking raw internal fields & jargon!
INTERNAL_JARGON_RE = re.compile(
    r"(?:46000|\bmos\b|\bkqi\b|rtt_ms|loss_ratio|stall_ratio|bitrate_kbps|\bkbps\b|p[1-5]\s*公式)",
    re.IGNORECASE,
)
EVAL_META_RE = re.compile(
    r"(?:假设性咨询|禁用边界|隐藏槽位|程序记忆|语义记忆|情景记忆|负例|反例|评测维度|ground\s*truth)",
    re.IGNORECASE,
)
AUDIENCE_SLANG_RE = re.compile(r"(?:家人们|上链接|老铁们|老铁)")
NON_LIVE_BANNED_RE = re.compile(r"(?:开播|开直播|推流|带货)")
TRAILING_Q_RE = re.compile(r"[？?]\s*$")
REQUIRED_3GPP_OPT1_KEYS = (
    "Intent ID", "Issuer/Owner", "Intent Priority", "Intent type",
    "Intent Description", "Object", "Constraint", "target",
)


def check_clean_text(text: str, *, allow_live_words: bool = True, is_final_agent: bool = False) -> list[str]:
    """Deterministic regex guard blocking internal fields, eval meta-jargon, and audience slang."""
    issues: list[str] = []
    txt = (text or "").strip()
    if len(txt) < 4:
        return ["empty or too short"]
    if INTERNAL_JARGON_RE.search(txt):
        issues.append(f"leaked internal jargon: {INTERNAL_JARGON_RE.search(txt).group(0)}")
    if EVAL_META_RE.search(txt):
        issues.append(f"leaked eval meta-term: {EVAL_META_RE.search(txt).group(0)}")
    if AUDIENCE_SLANG_RE.search(txt):
        issues.append(f"leaked livestream audience slang: {AUDIENCE_SLANG_RE.search(txt).group(0)}")
    if not allow_live_words and NON_LIVE_BANNED_RE.search(txt):
        issues.append(f"live wording on non-live app: {NON_LIVE_BANNED_RE.search(txt).group(0)}")
    if is_final_agent and (TRAILING_Q_RE.search(txt) or any(w in txt for w in ("请问您", "是否需要", "还需要吗"))):
        issues.append("final assistant turn must close cleanly without trailing question")
    return issues


def _validate_probe_output(
    user_turn1: str,
    sim_rule: str,
    case: dict[str, Any],
) -> list[str]:
    issues: list[str] = []
    modality = case.get("input_modality", "natural_language")
    probe_spec = case["probe_spec"]
    explicit = probe_spec.get("explicit_slots") or {}
    gold = case.get("gold_intent_template")
    app_id = gold.get("app") if isinstance(gold, dict) else None
    allow_live = app_id in (None, "douyin_live", "huya_live")

    txt = (user_turn1 or "").strip()
    if modality == "semi_structured_3gpp_opt1":
        try:
            obj = json.loads(txt)
        except json.JSONDecodeError:
            return ["semi_structured_3gpp_opt1 user_turn1 is not valid JSON"]
        if not isinstance(obj, dict):
            return ["semi_structured_3gpp_opt1 user_turn1 must be a JSON object"]
        req_set = set(REQUIRED_3GPP_OPT1_KEYS)
        missing = [k for k in REQUIRED_3GPP_OPT1_KEYS if k not in obj or not str(obj[k]).strip()]
        extra = sorted(set(obj.keys()) - req_set)
        if missing:
            issues.append(f"missing 3GPP Option 1 fields: {missing}")
        if extra:
            issues.append(f"unexpected extra 3GPP Option 1 fields: {extra}")
        check_str = " ".join(str(v) for v in obj.values())
        issues.extend(check_clean_text(check_str, allow_live_words=allow_live))
    else:
        issues.extend(check_clean_text(txt, allow_live_words=allow_live))

    explicit_str = json.dumps(explicit, ensure_ascii=False)
    for tok in probe_spec.get("forbidden_tokens") or []:
        if tok and len(tok) >= 2 and tok in txt and tok not in explicit_str:
            issues.append(f"leaked forbidden token: {tok}")

    # Cross-day +1 rollover guard: when day_word == "明天", user_turn1 must convey tomorrow!
    if explicit.get("day_word") == "明天" and not any(w in txt for w in ("明天", "明早", "明晚", "次日")):
        issues.append("cross-day +1 case must explicitly mention 明天/明早")

    # Controlled typo guard & unintended typo guard
    ctrl_typo = explicit.get("controlled_typo_surface")
    if ctrl_typo and modality == "natural_language" and ctrl_typo not in txt:
        issues.append(f"missing requested controlled typo surface: {ctrl_typo}")
    if not ctrl_typo and "网路" in txt:
        issues.append("unintended typo '网路' when controlled_typo_surface is absent")

    # Explicit required date mention guard (e.g., F1_NEG must state exact reference date)
    req_dates = explicit.get("required_date_mentions") or []
    if req_dates and not any(d in txt for d in req_dates):
        issues.append(f"missing explicit reference date mention (need one of {req_dates})")

    if case.get("user_simulator_spec"):
        if not sim_rule:
            issues.append("missing simulator_reply_rule for multi-turn case")
        else:
            sim_issues = check_clean_text(sim_rule, allow_live_words=True)
            issues.extend([f"reply_rule:{x}" for x in sim_issues])
            if case.get("primitive") == "f3_procedural_clarify_and_route" and any(
                bad in sim_rule for bad in ("不透露观看直播", "不透露具体用途", "不透露用途")
            ):
                issues.append("reply_rule must answer sub_service (观看直播) in follow-up turns, not withhold it")
    return issues


def _generate_stage_a_dialogue_dual_agent(
    persona: dict[str, Any],
    ev: dict[str, Any],
    cfg: dict[str, Any],
    client: DashScopeClient,
    style_rules: list[str],
    telemetry: dict[str, Any],
) -> tuple[list[dict[str, str]], list[str]]:
    """Turn-by-turn dual-agent isolated Stage A dialogue generation (zero role-reversal / slang bleed)."""
    model = cfg["llm"]["generator_model"]
    max_retries = int(cfg["llm"].get("max_retries", 3))
    spec = ev["dialogue_spec"]
    tc = int(spec.get("turn_count", 2))
    u_spec = spec.get("user_spec") or {}
    a_spec = spec.get("agent_spec") or {}
    allow_live = ev.get("app") in (None, "douyin_live", "huya_live")

    turns: list[dict[str, str]] = []
    for t_idx in range(tc):
        is_user = (t_idx % 2 == 0)
        is_final_agent = (not is_user) and (t_idx == tc - 1)
        if is_user:
            goal = u_spec.get("turn1_goal" if t_idx == 0 else "turn3_goal") or u_spec.get("goal", "")
            forbidden = list(u_spec.get("turn1_forbidden") or []) if t_idx == 0 else []
            required_any = list(u_spec.get("turn1_required_any") or []) if t_idx == 0 else []
            is_semi_t1 = (t_idx == 0) and (ev.get("input_modality") == "semi_structured_3gpp_opt1")
            payload = {
                "archetype": persona["archetype"],
                "persona_style": persona["speaking_style"],
                "verbal_habits": persona["verbal_habits"],
                "forbidden_phrases": persona["forbidden_phrases"],
                "venue": ev["venue"],
                "input_modality": "semi_structured_3gpp_opt1" if is_semi_t1 else "natural_language",
                "semi_structured_3gpp_opt1": spec.get("semi_structured_3gpp_opt1") if is_semi_t1 else None,
                "turn_goal": goal,
                "user_experience_req": u_spec.get("user_experience_req"),
                "turn_forbidden": forbidden,
                "history": turns,
                "style_rules": style_rules,
            }
            sys_prompt = STAGE_A_SEMI_STRUCTURED_TURN_SYSTEM if is_semi_t1 else STAGE_A_USER_TURN_SYSTEM
        else:
            is_semi_t1 = False
            goal = a_spec.get("turn2_goal" if t_idx == 1 else "turn4_goal") or a_spec.get("goal", "")
            forbidden = []
            required_any = []
            payload = {
                "venue": ev["venue"],
                "agent_goal": goal,
                "is_final_turn": is_final_agent,
                "history": turns,
            }
            sys_prompt = STAGE_A_AGENT_TURN_SYSTEM

        content = ""
        issues: list[str] = ["uninitialized"]
        for attempt in range(max_retries + 1):
            req_pl = payload if attempt == 0 else {**payload, "previous_errors_to_fix": issues}
            if attempt > 0:
                telemetry["feedback_retries"] += 1
            res = client.call_json_sync(
                model=model,
                system=sys_prompt,
                user=json.dumps(req_pl, ensure_ascii=False),
                max_tokens=360 if is_semi_t1 else 300,
                temperature=min(0.92, float(cfg["llm"]["temperature"]) + 0.08 * attempt),
                tag=f"{'v41semi' if is_semi_t1 else 'v40'}:{ev['node_id']}:{ev['role']}:t{t_idx + 1}:a{attempt}",
                bypass_cache=(attempt > 0),
            )
            raw_c = res.get("content")
            content = json.dumps(raw_c, ensure_ascii=False) if isinstance(raw_c, dict) else str(raw_c or "").strip()
            if is_semi_t1:
                try:
                    obj = json.loads(content)
                    if not isinstance(obj, dict):
                        issues = ["Stage A semi_structured_3gpp_opt1 turn1 must be a JSON object"]
                    else:
                        req_set = set(REQUIRED_3GPP_OPT1_KEYS)
                        miss = [k for k in REQUIRED_3GPP_OPT1_KEYS if k not in obj or not str(obj[k]).strip()]
                        extra = sorted(set(obj.keys()) - req_set)
                        issues = []
                        if miss:
                            issues.append(f"missing 3GPP Option 1 fields: {miss}")
                        if extra:
                            issues.append(f"extra 3GPP Option 1 fields: {extra}")
                        issues.extend(check_clean_text(" ".join(str(v) for v in obj.values()), allow_live_words=allow_live))
                except json.JSONDecodeError:
                    issues = ["Stage A semi_structured_3gpp_opt1 turn1 is not valid JSON"]
            else:
                issues = check_clean_text(
                    content,
                    allow_live_words=allow_live if is_user else True,
                    is_final_agent=is_final_agent,
                )
            if is_user and any(w in content for w in ("已为您", "请问您需要", "遵照您的要求")):
                issues.append("user turn sounded like assistant")
            content_for_forbid = content.replace(str(ev.get("venue") or ""), "")
            for ftok in forbidden:
                if ftok and ftok in content_for_forbid:
                    issues.append(f"user turn leaked forbidden token: {ftok}")
            if required_any and not any(rk.lower() in content.lower() for rk in required_any):
                issues.append(f"user turn missed required detail (must include one of {required_any})")
            if not issues:
                break

        if issues:
            return [], [f"turn {t_idx + 1} failed: {'; '.join(issues)}"]
        turns.append({"role": "user" if is_user else "assistant", "content": content})

    return turns, []


def realize_samples_with_llm(
    samples: list[dict[str, Any]],
    cfg: dict[str, Any],
    client: DashScopeClient,
    registry: dict[str, Any],
) -> dict[str, Any]:
    """Generate dual-agent Stage A dialogues & 2-modality Stage B probes, then run dual-level cosine dedup."""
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

    for s in samples:
        p = s["profile"]
        for ev in s["stage_a_events"]:
            if ev["carrier"] != "dialogue":
                continue
            turns, errs = _generate_stage_a_dialogue_dual_agent(p, ev, cfg, client, style_rules, telemetry)
            if not errs:
                ev["dialogue_turns"] = turns
                telemetry["dialogues_generated"] += 1
            else:
                ev["dialogue_turns"] = []
                ev["generation_error"] = "; ".join(errs)
                telemetry["dialogues_failed"] += 1
                logger.error("Stage A dialogue failed (%s): %s", ev["node_id"], errs)

    probe_jobs: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
    for s in samples:
        p = s["profile"]
        for case in s["stage_b_eval_cases"]:
            payload = {
                "case_id": case["case_id"],
                "input_modality": case.get("input_modality", "natural_language"),
                "frequency_band": case.get("frequency_band", "cold_start"),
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
        {"model": model, "system": STAGE_B_PROBE_SYSTEM, "user": json.dumps(pl, ensure_ascii=False), "max_tokens": 580, "tag": f"v321:{case['case_id']}"}
        for _, case, pl in probe_jobs
    ]
    probe_resps = client.batch_call_json(probe_reqs)
    for (s, case, pl), res in zip(probe_jobs, probe_resps):
        q_raw = res.get("user_turn1")
        q_text = json.dumps(q_raw, ensure_ascii=False) if isinstance(q_raw, dict) else str(q_raw or "").strip()
        sim_rule = str(res.get("simulator_reply_rule") or "").strip()
        issues = _validate_probe_output(q_text, sim_rule, case)
        attempt = 0
        while issues and attempt < max_retries:
            attempt += 1
            telemetry["feedback_retries"] += 1
            retry_pl = {**pl, "previous_errors_to_fix": issues}
            res = client.call_json_sync(
                model=model,
                system=STAGE_B_PROBE_SYSTEM,
                user=json.dumps(retry_pl, ensure_ascii=False),
                max_tokens=580,
                temperature=min(0.95, float(cfg["llm"]["temperature"]) + 0.1 * attempt),
                tag=f"v321:{case['case_id']}:retry{attempt}",
                bypass_cache=True,
            )
            q_raw = res.get("user_turn1")
            q_text = json.dumps(q_raw, ensure_ascii=False) if isinstance(q_raw, dict) else str(q_raw or "").strip()
            sim_rule = str(res.get("simulator_reply_rule") or "").strip()
            issues = _validate_probe_output(q_text, sim_rule, case)

        if not issues:
            case["user_turn1"] = q_text
            if case.get("input_modality") == "semi_structured_3gpp_opt1":
                case["user_turn1_structured_opt1"] = json.loads(q_text)
            if case.get("user_simulator_spec"):
                case["user_simulator_spec"]["reply_rule"] = sim_rule
            telemetry["probes_generated"] += 1
        else:
            case["user_turn1"] = ""
            case["generation_error"] = "; ".join(issues)
            telemetry["probes_failed"] += 1
            logger.error("Probe generation failed (%s): %s", case["case_id"], issues)

    _dedup_probes_with_embeddings(samples, cfg, client, telemetry)
    return telemetry


def _text_for_embedding(case: dict[str, Any]) -> str:
    if case.get("input_modality") == "semi_structured_3gpp_opt1":
        obj = case.get("user_turn1_structured_opt1")
        if isinstance(obj, dict):
            return " ".join(str(obj.get(k, "")) for k in ("Intent Description", "Object", "Constraint", "target"))
    return str(case.get("user_turn1") or "")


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

    vectors = client.embed_texts([_text_for_embedding(c) for _, c in all_cases])
    kept_by_group: dict[str, list[tuple[str, list[float]]]] = {}
    kept_by_user: dict[str, list[tuple[str, list[float]]]] = {}

    for (s, case), vec in zip(all_cases, vectors):
        group_key = f"{case['primary_tag']}|{case['polarity']}|{case.get('input_modality', 'natural_language')}"
        uid = s["persona_id"]
        g_existing = kept_by_group.setdefault(group_key, [])
        u_existing = kept_by_user.setdefault(uid, [])

        g_sim = max((cosine_similarity(vec, ev) for _, ev in g_existing), default=0.0)
        u_sim = max((cosine_similarity(vec, ev) for _, ev in u_existing), default=0.0)
        max_sim = max(g_sim, u_sim)
        case["max_intra_group_cosine"] = round(g_sim, 4)
        case["max_intra_user_cosine"] = round(u_sim, 4)

        tries = 0
        while max_sim > threshold and tries < max_resamples:
            tries += 1
            telemetry["dedup_collisions"] += 1
            telemetry["dedup_resamples"] += 1
            p = s["profile"]
            avoid_examples = [txt for txt, _ in (g_existing[-2:] + u_existing[-2:])]
            retry_pl = {
                "case_id": case["case_id"],
                "input_modality": case.get("input_modality", "natural_language"),
                "archetype": p["archetype"],
                "persona_style": p["speaking_style"],
                "probe_spec": case["probe_spec"],
                "diversity_requirement": f"请彻底换一种口语句式与切入角度重写，严禁与以下已有问句雷同：{avoid_examples}",
            }
            res = client.call_json_sync(
                model=model,
                system=STAGE_B_PROBE_SYSTEM,
                user=json.dumps(retry_pl, ensure_ascii=False),
                max_tokens=580,
                temperature=min(0.95, float(cfg["llm"]["temperature"]) + 0.12 * tries),
                tag=f"v321:{case['case_id']}:dedup{tries}",
                bypass_cache=True,
            )
            q_raw = res.get("user_turn1")
            cand_q = json.dumps(q_raw, ensure_ascii=False) if isinstance(q_raw, dict) else str(q_raw or "").strip()
            cand_sim_rule = str(res.get("simulator_reply_rule") or (case.get("user_simulator_spec") or {}).get("reply_rule") or "").strip()
            if not _validate_probe_output(cand_q, cand_sim_rule, case):
                cand_embed_txt = cand_q
                if case.get("input_modality") == "semi_structured_3gpp_opt1":
                    obj = json.loads(cand_q)
                    cand_embed_txt = " ".join(str(obj.get(k, "")) for k in ("Intent Description", "Object", "Constraint", "target"))
                cand_vec = client.embed_texts([cand_embed_txt])[0]
                ng_sim = max((cosine_similarity(cand_vec, ev) for _, ev in g_existing), default=0.0)
                nu_sim = max((cosine_similarity(cand_vec, ev) for _, ev in u_existing), default=0.0)
                new_sim = max(ng_sim, nu_sim)
                if new_sim < max_sim:
                    case["user_turn1"] = cand_q
                    if case.get("input_modality") == "semi_structured_3gpp_opt1":
                        case["user_turn1_structured_opt1"] = json.loads(cand_q)
                    vec = cand_vec
                    max_sim = new_sim
                    case["max_intra_group_cosine"] = round(ng_sim, 4)
                    case["max_intra_user_cosine"] = round(nu_sim, 4)
        embed_label = _text_for_embedding(case)
        g_existing.append((embed_label, vec))
        u_existing.append((embed_label, vec))
