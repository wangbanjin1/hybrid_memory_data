"""Dual-agent isolated Stage A dialogue generator + 2-modality Stage B generator + dual-level cosine dedup (V3.2)."""

from __future__ import annotations

import json
from src.pipeline.expression_render import expression_plan, expression_errors
from src.pipeline import eval_direction
import logging
import re
from typing import Any

from src.pipeline.expression_diversity import validate_speech_act_style
from src.pipeline.llm_client import DashScopeClient, cosine_similarity
from src.pipeline.prompts.dialogue_prompts import (
    STAGE_A_AGENT_TURN_SYSTEM,
    STAGE_A_SEMI_STRUCTURED_TURN_SYSTEM,
    STAGE_A_USER_TURN_SYSTEM,
    STAGE_B_PROBE_SYSTEM,
)
from src.pipeline.time_expression import validate_time_expression_style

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
EXPLICIT_CLOCK_RE = re.compile(r"(?:[01]?\d|2[0-3])\s*(?:[:：]\s*[0-5]\d|点(?:半|[0-5]?\d分?)?)")
EXACT_CALENDAR_DATE_RE = re.compile(r"(?:\d{1,2}\s*月\s*\d{1,2}\s*[日号])|(?:\d{4}-\d{1,2}-\d{1,2})")
FULL_YEAR_DATE_RE = re.compile(r"(?:20\d{2}\s*[年\-/]\s*\d{1,2})|(?:\d{4}-\d{1,2}-\d{1,2})")
ADJACENT_REL_DATE_CAL_RE = re.compile(r"(?:今天|今晚|今早|明天|明晚|明早|明日|今日)[，,\s]*0?\d{1,2}\s*月\s*0?\d{1,2}\s*[日号]")
CORRUPTED_ALPHA_CLOCK_RE = re.compile(r"(?<![a-zA-Z0-9])[a-z]\s*点(?![击赞评])")
RES_MENTION_RE = re.compile(r"(2160|1080|720|540|480|360|270)\s*[pP]")
TODAY_DATE_WORDS: tuple[str, ...] = ("今天", "今晚", "今早", "今日", "当天")
TOMORROW_DATE_WORDS: tuple[str, ...] = ("明天", "明早", "明晚", "明儿", "明日", "次日")
OTHER_FUTURE_DATE_WORDS: tuple[str, ...] = ("后天", "大后天", "下周", "过两天")
REQUIRED_3GPP_OPT1_KEYS = (
    "Intent ID", "Issuer/Owner", "Intent Priority", "Intent type",
    "Intent Description", "Object", "Constraint", "target",
)


def check_relative_date_consistency(txt: str, day_word: str | None) -> list[str]:
    """Bidirectional guard preventing relative-date drift (今天 vs 明天 vs explicit YYYY-MM-DD)."""
    if not day_word:
        return []
    dw = str(day_word).strip()
    issues: list[str] = []
    if dw == "今天":
        bad = [w for w in (TOMORROW_DATE_WORDS + OTHER_FUTURE_DATE_WORDS) if w in txt]
        if bad:
            issues.append(f"day_word is 今天 but user_turn1 mentioned {bad}")
    elif dw == "明天":
        if not any(w in txt for w in TOMORROW_DATE_WORDS):
            issues.append("cross-day +1 case (day_word=明天) must mention 明天/明早/明晚/次日")
        bad = [w for w in (TODAY_DATE_WORDS + OTHER_FUTURE_DATE_WORDS) if w in txt]
        if bad:
            issues.append(f"day_word is 明天 but user_turn1 mentioned conflicting {bad}")
    elif re.match(r"^\d{4}-\d{2}-\d{2}$", dw):
        bad = [w for w in ("今天", "今晚", "今早", "明天", "明早", "明晚") if w in txt]
        if bad:
            issues.append(f"explicit date {dw} case must not say relative {bad}")
    return issues


def check_clean_text(text: str, *, allow_live_words: bool = True, is_final_agent: bool = False) -> list[str]:
    """Deterministic regex guard blocking internal fields, eval meta-jargon, and audience slang."""
    issues: list[str] = []
    txt = (text or "").strip()
    if len(txt) < 4:
        return ["empty or too short"]
    if (match := INTERNAL_JARGON_RE.search(txt)):
        issues.append(f"leaked internal jargon: {match.group(0)}")
    if (match := EVAL_META_RE.search(txt)):
        issues.append(f"leaked eval meta-term: {match.group(0)}")
    if (match := AUDIENCE_SLANG_RE.search(txt)):
        issues.append(f"leaked livestream audience slang: {match.group(0)}")
    if (match := CORRUPTED_ALPHA_CLOCK_RE.search(txt)):
        issues.append(f"corrupted letter clock token: {match.group(0)}")
    if not allow_live_words and (match := NON_LIVE_BANNED_RE.search(txt)):
        issues.append(f"live wording on non-live app: {match.group(0)}")
    if is_final_agent and (TRAILING_Q_RE.search(txt) or any(w in txt for w in ("请问您", "是否需要", "还需要吗"))):
        issues.append("final assistant turn must close cleanly without trailing question")
    return issues


def _validate_probe_output(
    user_turn1: str,
    sim_rule: str,
    case: dict[str, Any],
) -> list[str]:
    issues = eval_direction.case_errors(case,user_turn1)
    modality = case.get("input_modality", "natural_language")
    probe_spec = case["probe_spec"]
    explicit = probe_spec.get("explicit_slots") or {}
    gold = case.get("gold_intent_template")
    app_id = gold.get("app") if isinstance(gold, dict) else None
    allow_live = (
        app_id is None
        or "live" in str(app_id).lower()
        or (isinstance(gold, dict) and gold.get("sub_service") == "开直播")
        or case.get("primitive") in ("f3_procedural_clarify_and_route", "e4_stage_gain_generalize")
    )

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

    # Bidirectional relative-date guard (今天 / 明天 / explicit YYYY-MM-DD)
    issues.extend(check_relative_date_consistency(txt, explicit.get("day_word")))

    # F1 episodic positive subtypes: never reveal exact calendar MM月DD日/号!
    if explicit.get("forbid_exact_calendar_date"):
        cal_m = EXACT_CALENDAR_DATE_RE.search(txt)
        if cal_m:
            issues.append(f"episodic F1_POS case must not reveal exact date answer: {cal_m.group(0)}")
    if explicit.get("required_sub_service") and explicit["required_sub_service"] not in txt:
        issues.append(f"F1_POS_SUB_APP must name sub_service: {explicit['required_sub_service']}")
    if explicit.get("required_venue_ref") and explicit["required_venue_ref"] not in txt:
        issues.append(f"F1_POS_VENUE_REF must name venue: {explicit['required_venue_ref']}")
    if explicit.get("required_relative_day") and explicit["required_relative_day"] not in txt:
        issues.append(f"F1_POS_TIME_SHIFT must name relative day anchor: {explicit['required_relative_day']}")

    # F1 episodic time-shift guard: must express relative shift without fabricating an explicit clock time!
    if explicit.get("forbid_explicit_clock"):
        shift_m = int(explicit.get("time_shift_exact_min") or 0)
        if not any(w in txt for w in ("往后推", "推迟", "顺延", "延后", "晚")):
            issues.append("episodic time-shift case must state relative shift direction (往后推/顺延/推迟)")
        valid_shift_toks = [f"{shift_m}分钟", f"{shift_m}分"]
        if shift_m == 30:
            valid_shift_toks.extend(["半小时", "半个小时"])
        elif shift_m == 60:
            valid_shift_toks.extend(["1小时", "一小时", "一个小时"])
        if shift_m and not any(t in txt for t in valid_shift_toks):
            issues.append(f"episodic time-shift case must mention shift amount ({valid_shift_toks[0]})")
        clk_m = EXPLICIT_CLOCK_RE.search(txt)
        if clk_m:
            issues.append(f"episodic time-shift case must not fabricate explicit clock time: {clk_m.group(0)}")

    # Controlled time-window & speech-act expression style checks (for NL probes with assigned styles)
    if modality == "natural_language" and explicit.get("time_expr_style"):
        issues.extend(
            validate_time_expression_style(
                txt,
                explicit.get("time_expr_style"),
                explicit,
                gold_intent=case.get("gold_intent_template"),
            )
        )
    if modality == "natural_language" and explicit.get("speech_act_style"):
        issues.extend(
            validate_speech_act_style(txt, explicit.get("speech_act_style"), modality=modality)
        )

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
    if explicit.get("reference_date") and (match := ADJACENT_REL_DATE_CAL_RE.search(txt)):
        issues.append(
            f"relative day_word must not be glued directly before reference_date: {match.group(0)}"
        )

    # Holiday postpone experience guard: express natural holiday name without explicit full year YYYY-MM-DD
    if explicit.get("procedural_exp_id") == "EXP_HOLIDAY_POSTPONE" and modality == "natural_language":
        h_name = str(explicit.get("holiday_name") or "").strip()
        if h_name and h_name not in txt:
            issues.append(f"EXP_HOLIDAY_POSTPONE must name holiday: {h_name}")
        if (match := FULL_YEAR_DATE_RE.search(txt)):
            issues.append(f"EXP_HOLIDAY_POSTPONE must not output explicit year/ISO date: {match.group(0)}")
        bad_rel = [w for w in ("今天", "今晚", "今早", "明天", "明早", "明晚") if w in txt]
        if bad_rel:
            issues.append(f"holiday case must not mention relative {bad_rel}")

    if case.get("user_simulator_spec"):
        if not sim_rule:
            issues.append("missing simulator_reply_rule for multi-turn case")
        else:
            sim_issues = check_clean_text(sim_rule, allow_live_words=True)
            issues.extend([f"reply_rule:{x}" for x in sim_issues])
            mode = str(case.get("expected_interaction_mode") or "")
            if mode.startswith(("I2.", "I3.")) and mode not in ("I3.5", "I2.6") and isinstance(gold, dict) and isinstance(gold.get("kqi"), dict):
                gold_res = gold["kqi"].get("resolution")
                if gold_res is not None:
                    mentioned = {int(m) for m in RES_MENTION_RE.findall(sim_rule)}
                    if mentioned and int(gold_res) not in mentioned:
                        issues.append(f"reply_rule mentioned resolutions {sorted(mentioned)} without gold {gold_res}P")
    if (
        modality == "natural_language"
        and not case.get("requires_memory")
        and isinstance(gold, dict)
        and (
            case.get("expected_interaction_mode") in ("I1.1", "I1.2")
            or (
                not (case.get("expected_gt") or {}).get("expected_action")
                and "SINGLE_EXACT" in str(case.get("task_id") or "")
            )
        )
    ):
        intents = gold.get("multi_intents") or [gold]
        norm_txt = re.sub(r"\s+", "", txt)
        missing_targets = [
            g.get("app_cn") or g.get("sub_service")
            for g in intents
            if (g.get("app_cn") or "")
            and re.sub(r"\s+", "", str(g.get("app_cn") or "")) not in norm_txt
            and (not g.get("sub_service") or re.sub(r"\s+", "", str(g.get("sub_service") or "")) not in norm_txt)
        ]
        if missing_targets:
            issues.append(f"必须明确提及目标应用或业务：{'、'.join(str(x) for x in missing_targets)}")
        if not re.search(r"保障|同时保|保一|保住|稳住|稳一下|帮我保|要保|加速|优化|开通|流畅|不卡|别卡", norm_txt):
            issues.append("必须明确表达网络保障/加速/不卡诉求")
        if not re.search(r"\d+:\d+|点|小时|分钟|今晚|今天|明天|现在|下午|上午|晚上|早上", norm_txt):
            issues.append("必须明确包含时间表达（如今天/今晚/具体时刻或时长）")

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
    allow_live = (
        ev.get("app") is None
        or "live" in str(ev.get("app")).lower()
        or ev.get("sub_service") == "开直播"
        or ev.get("role") == "clarify_learn"
    )

    turns: list[dict[str, str]] = []
    for t_idx in range(tc):
        is_user = (t_idx % 2 == 0)
        is_final_agent = (not is_user) and (t_idx == tc - 1)
        if is_user:
            goal = u_spec.get("turn1_goal" if t_idx == 0 else "turn3_goal") or u_spec.get("goal", "")
            forbidden = list(u_spec.get("turn1_forbidden") or []) if t_idx == 0 else []
            required_any = list(u_spec.get("turn1_required_any") or []) if t_idx == 0 else []
            required_all = list(u_spec.get("turn1_required_all") or []) if t_idx == 0 else []
            is_semi_t1 = (t_idx == 0) and (ev.get("input_modality") == "semi_structured_3gpp_opt1")
            payload = {
                "archetype": persona["archetype"],
                "persona_style": "简洁规范、直述参数的草案表单风格" if is_semi_t1 else persona["speaking_style"],
                "verbal_habits": [] if is_semi_t1 else persona["verbal_habits"],
                "forbidden_phrases": persona["forbidden_phrases"],
                "venue": ev["venue"],
                "input_modality": "semi_structured_3gpp_opt1" if is_semi_t1 else "natural_language",
                "semi_structured_3gpp_opt1": spec.get("semi_structured_3gpp_opt1") if is_semi_t1 else None,
                "turn_goal": goal,
                "user_experience_req": u_spec.get("user_experience_req"),
                "turn_forbidden": forbidden,
                "must_include_all": required_all,
                "must_include_any": required_any,
                "history": turns,
                "style_rules": style_rules,
            }
            if not is_semi_t1:
                payload['意图表达'] = ev.get('expression_plan') or expression_plan(ev['node_id'],history=True)
            sys_prompt = STAGE_A_SEMI_STRUCTURED_TURN_SYSTEM if is_semi_t1 else STAGE_A_USER_TURN_SYSTEM
        else:
            is_semi_t1 = False
            goal = a_spec.get("turn2_goal" if t_idx == 1 else "turn4_goal") or a_spec.get("goal", "")
            forbidden = []
            required_any = []
            required_all = []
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
                tag=f"{'v42semi' if is_semi_t1 else 'v42'}:{ev['node_id']}:{ev['role']}:t{t_idx + 1}:a{attempt}",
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
            if is_user and not is_semi_t1:
                issues.extend(expression_errors(payload.get("意图表达"),content))
            if is_user and any(w in content for w in ("已为您", "请问您需要", "遵照您的要求")):
                issues.append("user turn sounded like assistant")
            content_for_forbid = content.replace(str(ev.get("venue") or ""), "")
            for ftok in forbidden:
                if ftok and ftok in content_for_forbid:
                    issues.append(f"user turn leaked forbidden token: {ftok}")
            if required_any and not any(rk.lower() in content.lower() for rk in required_any):
                issues.append(f"user turn missed required detail (must include one of {required_any})")
            for req_tok in required_all:
                if req_tok and req_tok not in content:
                    issues.append(f"user turn missed required alias/term: {req_tok}")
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
            ev['expression_plan'] = expression_plan(ev['node_id'],s.get('factor_paths',[]),history=True)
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
    if not any('direction_plan' in c for s in samples for c in s['stage_b_eval_cases']):
        eval_direction.plan(samples)
    for s in samples:
        p = s["profile"]
        for case in s["stage_b_eval_cases"]:
            is_semi_b = case.get("input_modality", "natural_language") == "semi_structured_3gpp_opt1"
            payload = {
                "case_id": case["case_id"],
                "input_modality": case.get("input_modality", "natural_language"),
                "frequency_band": case.get("frequency_band", "cold_start"),
                "archetype": p["archetype"],
                "persona_style": "简洁规范、直述参数的草案表单风格" if is_semi_b else p["speaking_style"],
                "verbal_habits": [] if is_semi_b else p["verbal_habits"],
                "forbidden_phrases": p["forbidden_phrases"],
                "primary_tag": case["primary_tag"],
                "polarity": case["polarity"],
                "expected_interaction_mode": case["expected_interaction_mode"],
                "probe_spec": case["probe_spec"],
                "style_rules": style_rules,
            }
            extra_guidance: list[str] = []
            if not is_semi_b:
                ep = expression_plan(case['case_id'], s.get('factor_paths', []))
                payload['意图表达'] = case['expression_plan'] = ep
                for req in ep.get('表达要求') or []:
                    if req:
                        extra_guidance.append(str(req))
            if case.get('direction_plan'):
                dir_note = ('表单方向由程序填入，不额外写方向，不新增字段。' if is_semi_b
                            else eval_direction.instruction(case['direction_plan']))
                payload['方向要求'] = dir_note
                if not is_semi_b:
                    extra_guidance.append(dir_note)
            if extra_guidance and isinstance(payload.get("probe_spec"), dict):
                ps_copy = dict(payload["probe_spec"])
                base_g = str(ps_copy.get("expression_guidance") or "").strip()
                ps_copy["expression_guidance"] = " ".join([base_g, *extra_guidance]).strip()
                payload["probe_spec"] = ps_copy
            probe_jobs.append((s, case, payload))

    probe_reqs = [
        {"model": model, "system": STAGE_B_PROBE_SYSTEM, "user": json.dumps(pl, ensure_ascii=False), "max_tokens": 580, "tag": f"v322:{case['case_id']}"}
        for _, case, pl in probe_jobs
    ]
    probe_resps = client.batch_call_json(probe_reqs)
    for (s, case, pl), res in zip(probe_jobs, probe_resps):
        q_raw = eval_direction.pin_form(case,res.get("user_turn1"))
        q_text = json.dumps(q_raw, ensure_ascii=False) if isinstance(q_raw, dict) else str(q_raw or "").strip()
        sim_rule = str(res.get("simulator_reply_rule") or "").strip()
        issues = _validate_probe_output(q_text, sim_rule, case) + expression_errors(pl.get("意图表达"),q_text)
        attempt = 0
        probe_max_retries = max(max_retries, 4)
        while issues and attempt < probe_max_retries:
            attempt += 1
            telemetry["feedback_retries"] += 1
            retry_pl = {**pl, "previous_errors_to_fix": issues}
            res = client.call_json_sync(
                model=model,
                system=STAGE_B_PROBE_SYSTEM,
                user=json.dumps(retry_pl, ensure_ascii=False),
                max_tokens=580,
                temperature=min(0.95, float(cfg["llm"]["temperature"]) + 0.1 * attempt),
                tag=f"v322:{case['case_id']}:retry{attempt}",
                bypass_cache=True,
            )
            q_raw = eval_direction.pin_form(case,res.get("user_turn1"))
            q_text = json.dumps(q_raw, ensure_ascii=False) if isinstance(q_raw, dict) else str(q_raw or "").strip()
            sim_rule = str(res.get("simulator_reply_rule") or "").strip()
            issues = _validate_probe_output(q_text, sim_rule, case) + expression_errors(pl.get("意图表达"),q_text)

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

    if telemetry['dialogues_failed'] or telemetry['probes_failed']:
        raise ValueError(f"自然语言渲染不完整，禁止导出 {telemetry}")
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
                "意图表达":case.get("expression_plan"),
                "diversity_requirement": f"请彻底换一种口语句式与切入角度重写，严禁与以下已有问句雷同：{avoid_examples}",
            }
            res = client.call_json_sync(
                model=model,
                system=STAGE_B_PROBE_SYSTEM,
                user=json.dumps(retry_pl, ensure_ascii=False),
                max_tokens=580,
                temperature=min(0.95, float(cfg["llm"]["temperature"]) + 0.12 * tries),
                tag=f"v322:{case['case_id']}:dedup{tries}",
                bypass_cache=True,
            )
            q_raw = eval_direction.pin_form(case,res.get("user_turn1"))
            cand_q = json.dumps(q_raw, ensure_ascii=False) if isinstance(q_raw, dict) else str(q_raw or "").strip()
            cand_sim_rule = str(res.get("simulator_reply_rule") or (case.get("user_simulator_spec") or {}).get("reply_rule") or "").strip()
            if not _validate_probe_output(cand_q, cand_sim_rule, case) and not expression_errors(case.get("expression_plan"),cand_q):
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
