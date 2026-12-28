"""Translate scheduled factors into native storyline inputs and searchable labels."""

import random
from copy import deepcopy
from datetime import datetime
from functools import cache, lru_cache
from typing import Any

from src.assessment_plan.sampling_scheduler import Sample, rt
from src.pipeline.config import load_config, resolve_repo_path
from src.pipeline.habit_evidence import HABIT, audit_habit
from src.pipeline.intent_constraints import bind_evaluation, catalogue
from src.pipeline.llm_generator import realize_samples_with_llm
from src.pipeline.memory_state_machine import NOISE_ROLES, init_cold_memory_state
from src.pipeline.probe_builder import build_probe_spec, fill_dry_run_surface, legal_kqi_for_user
from src.pipeline.procedural_pool import select_procedural_experience
from src.pipeline.qa_workbench_builder import classify_reference_action
from src.pipeline.registry_sync import load_effective_registry
from src.pipeline.rolling_profile_builder import (
    build_consistent_profile,
    load_full_persona_pool,
    select_base_seed,
    validate_profile_consistency,
)
from src.pipeline.rolling_task_planner import TASK_META, supported_history_check_tasks
from src.pipeline.rolling_track_router import (
    _parse_storyline_signals,
    compute_storyline_richness,
    factor_paths,
    resolve_max_cases_for_track,
)
from src.pipeline.rolling_procedures import PROCEDURES, ROUTE, supports_procedure
from src.pipeline.rule_engine import BusinessRuleEngine
from src.pipeline.seed_enricher import enrich_personas
from src.pipeline.seed_loader import load_and_clean_seeds
from src.pipeline.storyline_engine import build_user_storyline_and_specs
from src.pipeline.subtype_registry import load_eval_subtypes
from src.pipeline.task_allocator import (
    PRIMITIVE_SPECS,
    _pick_whitelisted_simulator,
    _sample_user_factor_card,
    checkpoint_for_subtype,
    compute_complexity_tier,
)

@cache
def _ood_and_cross_scene_materials() -> dict[str, Any]:
    return catalogue()[1]


def _apply_ood_and_cross_scene_materials(
    cases: list[dict[str, Any]],
    f: dict[str, Any],
    paths: list[str],
    rng: random.Random,
) -> None:
    """Bind rich externalized cross-scene / OOD materials to BOTH history and no-history samples."""
    mats = _ood_and_cross_scene_materials()
    is_ph = bool(f.get("是否跨场景占位"))
    if is_ph and cases:
        dom = str(f.get("业务与应用") or "")
        cs_map = mats["cross_scene"]
        domain_key = dom if dom in cs_map else "跨大场景多业务"
        item = rng.choice(cs_map[domain_key])
        target = next((c for c in cases if c.get("subtype_id") == "I3_NEG_OOD_REFUSAL"), cases[0])
        target["probe_spec"]["explicit_slots"].update(
            ood_domain=domain_key,
            ood_hint=item["hint"],
            cross_scene_sub_intent=item["sub_intent"],
            material_id=item["id"],
        )
        target["probe_spec"]["expression_guidance"] = (
            f"自然日常口语表达「{domain_key}」场景诉求（具体内容：{item['hint']}），"
            "清晰体现该跨场景业务特征，不使用历史网络保障偏好。"
        )
        target["subtype_cn"] = f"跨场景意图识别：{domain_key}"
        return

    is_adj = "意图表达 / 诉求主干 / 边界与语用特征 / 相邻业务越界 / 是" in paths
    is_gen = "意图表达 / 诉求主干 / 边界与语用特征 / 通用域外请求 / 是" in paths
    for c in cases:
        if c.get("subtype_id") != "I3_NEG_OOD_REFUSAL":
            continue
        if is_adj and not is_gen:
            pool = mats["ood_adjacent"]
        elif is_gen and not is_adj:
            pool = mats["ood_general"]
        else:
            pool = mats["ood_general"] + mats["ood_adjacent"]
        item = rng.choice(pool)
        c["probe_spec"]["explicit_slots"].update(
            ood_domain=item["domain"],
            ood_hint=item["hint"],
            material_id=item["id"],
        )
        c["probe_spec"]["expression_guidance"] = (
            f"自然日常口语提出域外请求（{item['domain']}：{item['hint']}），"
            "检验1-2轮礼貌说明能力边界并收口"
        )


@lru_cache(maxsize=8)
def _personas(seed: int):
    cfg = load_config()
    cfg["seed"] = seed
    cfg["llm"]["enabled"] = False
    seeds = load_and_clean_seeds(
        resolve_repo_path(cfg["paths"]["raw_profiles"]), max_users=int(cfg["dataset"]["max_users"])
    )
    return enrich_personas(seeds, cfg, resolve_repo_path(cfg["paths"]["cache_dir"]))


@cache
def _subtypes():
    return {x["subtype_id"]: x for x in load_eval_subtypes()}


def _task_ids(sample, uid, history, sig, counts):
    f = sample.plan["f"]
    hits = [t["任务标识"] for i, t in enumerate(rt.tree["任务审核"]) if sample.tasks >> i & 1]
    if f.get("是否跨场景占位"):
        return ["I3_NEG_OOD_REFUSAL"]
    direct = "I1_POS_SINGLE_EXACT"
    if not history:
        intent_hits = [t for t in hits if t.startswith("I") and t in _subtypes()]
        intent_fallbacks = sorted(
            [
                "I1_POS_SINGLE_EXACT",
                "I2_POS_CLARIFY_MISSING",
                "I2_NEG_HYPOTHETICAL_CONSULT",
                "I1_NEG_PROTECT_UNTOUCHED",
                "I3_NEG_OOD_REFUSAL",
            ],
            key=lambda t: counts.get(t, 0),
        )
        return [*intent_hits, direct, *intent_fallbacks]
    candidates = []
    procedure = next((t for t in PROCEDURES if t in hits and supports_procedure(t, f)), None)
    if procedure:
        candidates.append(procedure)
    elif sig["has_proc"]:
        candidates.append("F3_POS_" + select_procedural_experience(uid)["exp_id"])
    if sig["has_same_day"]:
        candidates.append("F1_NEG_SAME_DAY_AMBIGUOUS")
    if sig["has_pref_change"] and not sig["is_ttl_change"]:
        candidates.append("M2_POS_IMPLICIT_MIGRATION")
    if sig["has_stalling"] or sig["has_side_track"] or sig["is_ttl_change"]:
        candidates.append("F1_POS_QUALITY_FILTER" if sig["has_stalling"] else "M2_POS_DURING_TTL")
    if sig["is_unformed_pref"] or any("偶发未达门槛" in p for p in sig["story_paths"]):
        candidates.append("M2_NEG_WEAK_FREQ")
    if f.get("周期粒度") and f.get("形成来源") == "重复归纳" and not sig["is_unformed_pref"]:
        candidates.append("F2_POS_PERIODIC_RESTORE")
    candidates.extend(t for t in hits if t in _subtypes() and not t.startswith(("E4", "F3")))
    if sig["noise_cnt"] or f.get("事件执行状态") == "仅咨询":
        candidates.append("M1_NEG_CONSULT_REJECT")
    if sig["is_ttl_change"] or sig["has_stalling"]:
        candidates.append("M2_POS_AFTER_TTL_OR_UPDATE")
    fallback = [
        "M1_POS_FREQ_HABIT",
        "F2_POS_ALIAS_SCOPED",
        "M1_NEG_CONSULT_REJECT",
        "F1_POS_QUALITY_FILTER",
        "I2_POS_CLARIFY_MISSING",
        "I2_NEG_HYPOTHETICAL_CONSULT",
        "I1_NEG_PROTECT_UNTOUCHED",
        "I3_NEG_OOD_REFUSAL",
    ]
    candidates.extend(sorted(fallback, key=lambda t: counts.get(t, 0)))
    first = next(t for t in candidates if _subtypes()[t]["requires_memory"])
    return [first, *candidates, direct]


def _tasks(sample, profile, history, sig, counts, limit, rng, registry):
    uid = profile["persona_id"]
    dims = {d["code"]: d for d in registry["minimal_dimensions"]}
    tasks = []
    seen = set()
    for tid in _task_ids(sample, uid, history, sig, counts):
        sub = _subtypes()[tid]
        prim = sub["primitive"]
        if prim in seen:
            continue
        seen.add(prim)
        spec = PRIMITIVE_SPECS[prim]
        modes = [m for m in sub["allowed_modes"] if m in spec["allowed_modes"]]
        mode = sample.plan["f"].get("交互模式")
        if mode not in modes:
            mode = modes[0]
        tag = sub["primary_tag"]
        sim = _pick_whitelisted_simulator(prim, mode, rng, {})
        tasks.append(
            dict(
                task_id=f"{uid}_T{len(tasks) + 1:02d}_{tid}",
                persona_id=uid,
                partition="Eval",
                primary_tag=tag,
                secondary_tags=[],
                is_composite=False,
                polarity=sub["polarity"],
                subtype_id=tid,
                subtype_cn=sub["subtype_cn"],
                requires_memory=sub["requires_memory"],
                expected_interaction_mode=mode,
                primitive=prim,
                frequency_band=spec["frequency_band"],
                checkpoint_anchor=checkpoint_for_subtype(prim, tid),
                input_modality=profile["sample_factor_card"]["input_modality"]
                if not tasks and tid not in PROCEDURES
                else "natural_language",
                typo_variant_enabled=False,
                include_optional_kqi=False,
                simulator_persona=sim,
                is_e4_heldout=False,
                e4_stage_pair=None,
                complexity_tier=compute_complexity_tier(
                    dims[tag], sub["polarity"], [], mode, sub["requires_memory"], prim
                ),
            )
        )
        if tid == ROUTE:
            tasks[-1]["resource_type"] = ("通用规则", "个人权益")[counts.get(tid, 0) % 2]
        if len(tasks) == limit:
            break
    return tasks


def _intent_only(profile, tasks, rules, rng, placeholder, internal_loc_map=None):
    card = profile["sample_factor_card"]
    app, other = profile["dominant_apps"][:2]
    sub = card["primary_sub_service"]
    other_sub = rules.apps[other]["sub_services"][0]
    raw_venues = list((profile.get("location_mapping_hidden") or internal_loc_map or {}).values())
    venues = raw_venues if len(raw_venues) >= 2 else ["室内默认场所", "常用场所"]
    ctx = dict(
        peak_h=18,
        last_stage_a_dt=datetime(2026, 1, 1),
        primary_app=app,
        primary_sub=sub,
        primary_kqi=legal_kqi_for_user(app, sub, profile["package_tier"], rules),
        unseen_app=app,
        unseen_sub=sub,
        branch_app=other,
        branch_sub=other_sub,
        branch_kqi=legal_kqi_for_user(other, other_sub, profile["package_tier"], rules),
        v_main=venues[0],
        v_ent=venues[1],
    )
    cases = [build_probe_spec(profile, t, i, ctx, rules, rng) for i, t in enumerate(tasks)]
    if placeholder:
        cases[0]["probe_spec"]["explicit_slots"].update(
            ood_hint=placeholder, ood_domain="跨场景占位"
        )
        cases[0]["probe_spec"]["expression_guidance"] = "仅表达指定跨场景请求，不使用历史偏好。"
        cases[0]["subtype_cn"] = "跨场景意图识别占位"
    card.update(
        stage_a_count=0,
        stage_b_count=len(cases),
        active_storyline_modules=[],
        target_stage_a_events=0,
        time_span_days=0,
        density="无（纯意图无历史）",
        topology="无（纯意图无历史）",
        ttl_days=0,
        noise_band="none",
    )
    return dict(
        persona_id=profile["persona_id"],
        partition="Eval",
        source_seed_id=profile["source_seed_id"],
        e4_enabled=False,
        noise_band=card["noise_band"],
        profile=profile,
        sample_factor_card=card,
        memory_blueprint={},
        active_storyline_modules=[],
        stage_a_events=[],
        multi_point_snapshots=[],
        final_gold_memory_state=init_cold_memory_state(),
        stage_b_eval_cases=cases,
    )


def _add_labels(row, rules):
    for ev in row["stage_a_events"]:
        noise = ev["role"] in NOISE_ROLES
        ev["event_role"] = ev["role"]
        ev["structured_label"] = dict(
            app_id=ev.get("app"),
            sub_service=ev.get("sub_service"),
            is_noise=noise,
            should_write_memory=not noise,
        )
    for case in row["stage_b_eval_cases"]:
        tid = case["subtype_id"]
        meta = TASK_META.get(tid, {})
        gold = case["gold_intent_template"] or {}
        app = gold.get("app")
        retrieval = case["retrieval_eval_spec"]
        category, badge, desc = classify_reference_action(case)
        case["reference_action"] = dict(category=category, badge=badge, description=desc)
        case.update(
            task_id=tid,
            task_title=case["subtype_cn"],
            task_group=case["primary_tag"],
            case_kind="single_memory" if case["requires_memory"] else "pure_intent",
        )
        case["expected_gt"] = dict(
            expected_slots=dict(gold, app_id=app, app_cn=rules.apps.get(app, {}).get("cn")),
            required_memory_count=retrieval["target_memory_count"]
            if case["requires_memory"]
            else 0,
            required_history_node_ids=case["gold_evidence_node_ids"],
            required_recall_categories=meta.get("必须召回类别", []),
            forbidden_tokens=case["probe_spec"]["forbidden_tokens"],
            expected_action=category,
            check_rule=meta.get("check", ""),
        )
        bind_evaluation(case)


def adapt_route(
    sample: Sample,
    uid: str,
    fingerprint: str,
    *,
    max_cases: int | None = None,
    task_counts: dict[str, int] | None = None,
    seed_usage_counts: dict[str, int] | None = None,
    degrade_to_intent: bool = False,
    seed: int = 42,
    cfg: dict[str, Any] | None = None,
    registry: dict[str, Any] | None = None,
    rule_engine: BusinessRuleEngine | None = None,
) -> dict[str, Any]:
    """Use the router decision to build a native memory storyline or standalone probes."""
    if cfg is None:
        cfg = load_config()
        cfg["seed"] = seed
        cfg["llm"]["enabled"] = False
    registry = registry or load_effective_registry(cfg)
    rules = rule_engine or BusinessRuleEngine(cfg["business_rules"])
    rng = random.Random(f"{seed}:{fingerprint}")
    plan = sample.plan
    paths = factor_paths(plan)
    info = compute_storyline_richness(plan, paths)
    history = not degrade_to_intent and info["track"] != "pure_intent"
    sig = _parse_storyline_signals(plan["f"], paths)
    f = plan["f"]

    # Layer 3: Three-part consistent user profile construction from full 300-user base pool
    pool = load_full_persona_pool(seed)
    base_seed = select_base_seed(pool, plan, paths, seed_usage_counts, rng)
    profile, internal_loc_map = build_consistent_profile(
        base_seed, uid, plan, paths, sig, history, rules, rng
    )
    consistency_errors = validate_profile_consistency(profile, plan, paths, history, rules)
    if consistency_errors:
        raise ValueError(f"Profile consistency check failed for {uid}: {consistency_errors}")

    app = profile["dominant_apps"][0]
    subs = rules.apps[app]["sub_services"]
    sub = f.get("子业务类型")
    span_by_dist = {"紧邻上轮": 14, "近距回溯": 21, "中距回溯": 35, "远距回溯": 60}
    card = _sample_user_factor_card(profile, cfg, rng)
    card.update(
        primary_app=app,
        primary_sub_service=sub if sub in subs else subs[0],
        time_span_days=span_by_dist.get(str(f.get("历史回溯距离") or ""), card["time_span_days"]),
        density=f.get("背景事件分布") or card["density"],
        noise_band=("low", "medium", "high")[min(sig["noise_cnt"], 2)],
        input_modality="semi_structured_3gpp_opt1"
        if f.get("输入形态") == "半结构化表单" and not f.get("是否跨场景占位")
        else "natural_language",
        stage_a_semi_structured_ratio=float(f.get("历史输入形态") == "半结构化表单"),
    )
    if history:
        requirements = {
            "MOD_SAME_DAY_PAIR": sig["has_same_day"],
            "MOD_PROCEDURAL_LEARN": sig["has_proc"],
            "MOD_TTL_BRANCH": sig["has_stalling"] or sig["has_side_track"] or sig["is_ttl_change"],
            "MOD_IMPLICIT_MIGRATION": sig["has_pref_change"] and not sig["is_ttl_change"],
            "MOD_NOISE_CONSULT": sig["noise_cnt"] > 0 or f.get("事件执行状态") == "仅咨询",
        }
        card["required_modules"] = [mod for mod, needed in requirements.items() if needed]
    profile.update(noise_band=card["noise_band"], sample_factor_card=card)
    effective_track = info["track"] if history else "pure_intent"
    case_limit = resolve_max_cases_for_track(effective_track, max_cases)
    tasks = _tasks(sample, profile, history, sig, task_counts or {}, case_limit, rng, registry)
    if history:
        # Provide internal venue map for storyline_engine, then restore strict isolated profile map
        work_profile = deepcopy(profile)
        if not work_profile["location_mapping_hidden"] and internal_loc_map:
            work_profile["location_mapping_hidden"] = dict(internal_loc_map)
        row = build_user_storyline_and_specs(work_profile, tasks, cfg, rules)
        profile["sample_factor_card"] = row["sample_factor_card"]
        row["profile"] = profile
    else:
        row = _intent_only(profile, tasks, rules, rng, None, internal_loc_map)
    _apply_ood_and_cross_scene_materials(row["stage_b_eval_cases"], f, paths, rng)
    row.update(
        factor_paths=paths,
        is_placeholder=bool(f.get("是否跨场景占位")),
        fingerprint=fingerprint,
        profile_consistency_passed=not consistency_errors,
        profile_consistency_errors=consistency_errors,
        storyline_track=info["track"] if history else "pure_intent",
        degraded_to_intent=degrade_to_intent or info["degraded_to_intent"],
        business_bindings=plan["bind"],
        matched_tasks=[t["subtype_id"] for t in tasks],
        history_check_tasks=supported_history_check_tasks(plan, history),
        planned_tasks=tasks,
        interaction_mode=f["交互模式"],
    )
    _add_labels(row, rules)
    # 仅记录规划阶段的真实命中状态。后续候选池补入不应冒充规划命中。
    planned = {
        t["任务标识"] for i, t in enumerate(rt.tree["任务审核"]) if sample.tasks >> i & 1
    }
    for case in row["stage_b_eval_cases"]:
        case["task_origin"] = "规划命中" if case["task_id"] in planned else "后续补入"
        if case["task_id"] == HABIT:
            case["habit_evidence_audit"] = audit_habit(row, case)
    return row if cfg["llm"]["enabled"] else fill_dry_run_surface(row)


def render_routes(rows, *, client, cfg, registry):
    return realize_samples_with_llm(rows, cfg, client, registry)
