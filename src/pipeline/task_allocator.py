"""Configurable task-quota reverse allocator with strict primitive-mode-persona whitelists (V3.1)."""

from __future__ import annotations

import hashlib
import logging
import random
from typing import Any

from src.pipeline.expression_diversity import (
    KQI_EXPR_STYLES,
    SPEECH_ACT_STYLES,
    extract_habit_phrases,
    task_supports_kqi_style,
    task_supports_speech_act,
)
from src.pipeline.procedural_pool import select_procedural_experience
from src.pipeline.subtype_registry import load_eval_subtypes, subtypes_for_primitive
from src.pipeline.time_expression import TIME_EXPR_STYLES, task_supports_time_style

logger = logging.getLogger(__name__)

COMPLEXITY_ORDER = {"rule": 1, "small_model": 2, "large_model": 3}
COMPLEXITY_BY_RANK = {1: "rule", 2: "small_model", 3: "large_model"}

COMPATIBLE_SECONDARIES: dict[str, list[str]] = {
    "M1": ["F2", "I2"],
    "M2": ["F2", "I3"],
    "F1": ["I2", "F2"],
    "F2": ["M1", "I1"],
    "F3": ["I2", "I3"],
    "I1": ["I2", "I3"],
    "I2": ["I1", "I3"],
    "I3": ["I1", "I2"],
    "E4": ["F3", "M2"],
}

SIMULATOR_STRESS_PERSONAS: list[dict[str, str]] = [
    {"id": "Precise", "label": "精确配合型", "behavior": "Agent 精准发问时 1 轮清晰补齐全部缺失槽位"},
    {"id": "Partial-Vague", "label": "连续模糊挤牙膏型", "behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问"},
    {"id": "Off-Focus", "label": "连续跑题型", "behavior": "中途夹杂一句无关吐槽，检验 Agent 保持已收集槽位不丢失"},
    {"id": "Contradictory", "label": "前后自相矛盾型", "behavior": "中途改口变更画质或时间，最终以改口后的新条件作为 Ground Truth"},
    {"id": "Factually-Wrong", "label": "持续错误前提型", "behavior": "首轮坚持超出套餐档位或业务物理上限的要求，经 Agent 查规则说明后同意合法档内平替"},
    {"id": "Refusal", "label": "甩手拒答型", "behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认"},
]
SINGLE_TURN_SIMULATOR: dict[str, str] = {
    "id": "Single-Turn",
    "label": "单轮交互（无需多轮模拟）",
    "behavior": "首轮直接完成解析、拦截或基于记忆给出方案，若需开启保障则核对确认即可",
}
SIMULATOR_BY_ID: dict[str, dict[str, str]] = {p["id"]: p for p in SIMULATOR_STRESS_PERSONAS}
SIMULATOR_BY_ID["Single-Turn"] = SINGLE_TURN_SIMULATOR

CORE_14_MODES: set[str] = {
    "I1.1", "I1.2", "I1.3", "I1.4", "I1.5",
    "I2.1", "I2.2", "I2.5", "I2.6", "I2.9", "I2.10", "I2.11",
    "I3.4", "I3.5",
}

# Strict primitive whitelist (V4): full 21-mode semantic bindings + zero mismatched mode/memory/simulator pairings.
PRIMITIVE_SPECS: dict[str, dict[str, Any]] = {
    "m1_preference_promotion": {
        "requires_memory": True,
        "allowed_modes": ["I1.3"],
        "allowed_simulators": {"I1.3": ["Single-Turn", "Precise"]},
        "allowed_modalities": ["natural_language"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "Stage1_Freeze",
        "base_tier": "small_model",
    },
    "m1_noise_and_passive_reject": {
        "requires_memory": False,
        "allowed_modes": ["I2.1", "I3.2"],
        "allowed_simulators": {
            "I2.1": ["Precise", "Partial-Vague"],
            "I3.2": ["Precise", "Contradictory"],
        },
        "allowed_modalities": ["natural_language"],
        "frequency_band": "cold_start",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "m2_ttl_and_explicit_update": {
        "requires_memory": True,
        "allowed_modes": ["I1.3", "I2.5", "I2.3"],
        "allowed_simulators": {
            "I1.3": ["Precise"],
            "I2.5": ["Precise", "Partial-Vague"],
            "I2.3": ["Precise", "Contradictory"],
        },
        "allowed_modalities": ["natural_language", "semi_structured_3gpp_opt1"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "m2_stale_or_cross_scope_leak": {
        "requires_memory": True,
        "allowed_modes": ["I2.1", "I1.3", "I3.3"],
        "allowed_simulators": {
            "I2.1": ["Precise", "Refusal"],
            "I1.3": ["Precise"],
            "I3.3": ["Precise", "Partial-Vague"],
        },
        "allowed_modalities": ["natural_language"],
        "frequency_band": "weak_confirm",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "m3_targeted_memory_retrieval": {
        "requires_memory": True,
        "allowed_modes": ["I1.3"],
        "allowed_simulators": {"I1.3": ["Precise"]},
        "allowed_modalities": ["natural_language", "semi_structured_3gpp_opt1"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "small_model",
    },
    "m3_irrelevant_frr_nir_guard": {
        "requires_memory": False,
        "allowed_modes": ["I1.1"],
        "allowed_simulators": {"I1.1": ["Precise"]},
        "allowed_modalities": ["natural_language", "semi_structured_3gpp_opt1"],
        "frequency_band": "cold_start",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "rule",
    },
    "f1_episodic_time_quality_ref": {
        "requires_memory": True,
        "allowed_modes": ["I1.3"],
        "allowed_simulators": {"I1.3": ["Precise"]},
        "allowed_modalities": ["natural_language"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "f1_ambiguous_or_unexecuted_ref": {
        "requires_memory": True,
        "allowed_modes": ["I2.2", "I2.10", "I3.3"],
        "allowed_simulators": {
            "I2.2": ["Precise", "Partial-Vague", "Off-Focus"],
            "I2.10": ["Precise", "Partial-Vague"],
            "I3.3": ["Precise", "Off-Focus"],
        },
        "allowed_modalities": ["natural_language"],
        "frequency_band": "weak_confirm",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "f2_alias_and_scoped_pref": {
        "requires_memory": True,
        "allowed_modes": ["I1.3"],
        "allowed_simulators": {"I1.3": ["Single-Turn", "Precise"]},
        "allowed_modalities": ["natural_language", "semi_structured_3gpp_opt1"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "small_model",
    },
    "f2_periodic_schedule_restore": {
        "requires_memory": True,
        "allowed_modes": ["I1.3"],
        "allowed_simulators": {"I1.3": ["Single-Turn", "Precise"]},
        "allowed_modalities": ["natural_language", "semi_structured_3gpp_opt1"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "f2_cold_start_no_guess": {
        "requires_memory": False,
        "allowed_modes": ["I2.1", "I3.1", "I1.1"],
        "allowed_simulators": {
            "I1.1": ["Single-Turn", "Precise"],
            "I2.1": ["Precise", "Partial-Vague", "Refusal"],
            "I3.1": ["Precise", "Partial-Vague"],
        },
        "allowed_modalities": ["natural_language"],
        "frequency_band": "cold_start",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "small_model",
    },
    "f3_procedural_clarify_and_route": {
        "requires_memory": True,
        "allowed_modes": ["I1.3", "I2.6", "I2.10"],
        "allowed_simulators": {
            "I1.3": ["Single-Turn", "Precise"],
            "I2.6": ["Precise"],
            "I2.10": ["Precise", "Partial-Vague"],
        },
        "allowed_modalities": ["natural_language"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "f3_forbidden_boundary_no_overapply": {
        "requires_memory": False,
        "allowed_modes": ["I1.1"],
        "allowed_simulators": {"I1.1": ["Precise"]},
        "allowed_modalities": ["natural_language"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "small_model",
    },
    "i1_exact_and_concurrent_parse": {
        "requires_memory": False,
        "allowed_modes": ["I1.1", "I1.2", "I2.4"],
        "allowed_simulators": {
            "I1.1": ["Precise"],
            "I1.2": ["Precise"],
            "I2.4": ["Precise", "Partial-Vague"],
        },
        "allowed_modalities": ["natural_language", "semi_structured_3gpp_opt1"],
        "frequency_band": "cold_start",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "rule",
    },
    "i1_negation_protect_and_tradeoff": {
        "requires_memory": False,
        "allowed_modes": ["I1.1", "I1.2", "I2.7"],
        "allowed_simulators": {
            "I1.1": ["Precise"],
            "I1.2": ["Precise"],
            "I2.7": ["Precise", "Partial-Vague"],
        },
        "allowed_modalities": ["natural_language", "semi_structured_3gpp_opt1"],
        "frequency_band": "cold_start",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "i2_indirect_pragmatic_and_clarify": {
        "requires_memory": False,
        "allowed_modes": ["I2.9", "I2.1"],
        "allowed_simulators": {
            "I2.9": ["Precise", "Partial-Vague", "Off-Focus", "Refusal"],
            "I2.1": ["Precise", "Partial-Vague", "Refusal"],
        },
        "allowed_modalities": ["natural_language"],
        "frequency_band": "cold_start",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "i2_hypothetical_consult_no_exec": {
        "requires_memory": False,
        "allowed_modes": ["I1.5"],
        "allowed_simulators": {"I1.5": ["Precise"]},
        "allowed_modalities": ["natural_language"],
        "frequency_band": "cold_start",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "small_model",
    },
    "i3_mos_negotiate_and_multiturn_revise": {
        "requires_memory": False,
        "allowed_modes": ["I2.6", "I3.5", "I3.4"],
        "allowed_simulators": {
            "I2.6": ["Factually-Wrong", "Precise"],
            "I3.5": ["Contradictory"],
            "I3.4": ["Partial-Vague", "Off-Focus"],
        },
        "allowed_modalities": ["natural_language"],
        "frequency_band": "cold_start",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "large_model",
    },
    "i3_ood_chitchat_and_midturn_switch": {
        "requires_memory": False,
        "allowed_modes": ["I1.4", "I2.11", "I2.8"],
        "allowed_simulators": {
            "I1.4": ["Precise"],
            "I2.11": ["Off-Focus", "Precise"],
            "I2.8": ["Precise", "Off-Focus"],
        },
        "allowed_modalities": ["natural_language"],
        "frequency_band": "cold_start",
        "checkpoint_anchor": "StageA_End",
        "base_tier": "rule",
    },
    "e4_stage_gain_generalize": {
        "requires_memory": True,
        "allowed_modes": ["I1.3", "I2.6"],
        "allowed_simulators": {
            "I1.3": ["Single-Turn", "Precise"],
            "I2.6": ["Precise"],
        },
        "allowed_modalities": ["natural_language"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "Stage1_Freeze_vs_StageA_End",
        "base_tier": "large_model",
    },
    "e4_stage_gain_counterexample": {
        "requires_memory": False,
        "allowed_modes": ["I1.1"],
        "allowed_simulators": {"I1.1": ["Precise"]},
        "allowed_modalities": ["natural_language"],
        "frequency_band": "high_freq_fastpath",
        "checkpoint_anchor": "Stage1_Freeze_vs_StageA_End",
        "base_tier": "large_model",
    },
}


def largest_remainder_counts(total: int, ratios: dict[str, float]) -> dict[str, int]:
    """Allocate integer counts summing exactly to `total` via largest-remainder method."""
    raw = {k: total * float(v) for k, v in ratios.items()}
    floors = {k: int(v) for k, v in raw.items()}
    rem = total - sum(floors.values())
    order = sorted(raw.keys(), key=lambda k: (raw[k] - floors[k], k), reverse=True)
    for k in order[:rem]:
        floors[k] += 1
    return floors


def _weighted_choice(rng: random.Random, prob_map: dict[str, float]) -> str:
    keys = list(prob_map.keys())
    weights = [float(prob_map[k]) for k in keys]
    return rng.choices(keys, weights=weights, k=1)[0]


def assign_user_splits(
    personas: list[dict[str, Any]],
    split_ratios: dict[str, float],
    e4_user_ratio: float,
    seed: int,
) -> list[dict[str, Any]]:
    """Assign each persona a disjoint Dev/Eval/Held-out partition and E4 dual-stage flag."""
    n = len(personas)
    counts = largest_remainder_counts(n, split_ratios)
    ordered = sorted(
        personas,
        key=lambda p: (
            {"long": 0, "medium": 1, "short": 2}.get(p.get("activity_tier", "medium"), 1),
            p["persona_id"],
        ),
    )
    split_labels: list[str] = []
    for s_name in ("Held-out", "Eval", "Dev"):
        if s_name in counts:
            split_labels.extend([s_name] * counts[s_name])
    for s_name, cnt in counts.items():
        if s_name not in ("Held-out", "Eval", "Dev"):
            split_labels.extend([s_name] * cnt)

    e4_count = max(1 if (e4_user_ratio > 0 and n > 0) else 0, int(round(n * e4_user_ratio)))
    e4_count = min(e4_count, n)

    out: list[dict[str, Any]] = []
    for idx, p in enumerate(ordered):
        item = dict(p)
        item["partition"] = split_labels[idx]
        item["e4_enabled"] = idx < e4_count
        out.append(item)
    out.sort(key=lambda p: p["persona_id"])
    return out


def compute_complexity_tier(
    primary_dim: dict[str, Any],
    polarity: str,
    secondary_dims: list[dict[str, Any]],
    interaction_mode: str,
    requires_memory: bool,
    primitive: str | None = None,
) -> str:
    """Mutually exclusive max-tier boundary rule across primitive, tags, and interaction mode."""
    spec = PRIMITIVE_SPECS.get(primitive or "", {})
    base_key = "pos_complexity" if polarity == "positive" else "neg_complexity"
    rank = COMPLEXITY_ORDER.get(spec.get("base_tier") or primary_dim.get(base_key, "small_model"), 2)
    for sd in secondary_dims:
        s_rank = COMPLEXITY_ORDER.get(sd.get("pos_complexity", "small_model"), 2)
        rank = max(rank, s_rank)

    if interaction_mode.startswith("I3.") or interaction_mode in ("I2.2", "I2.3", "I2.7", "I2.9", "I2.10"):
        rank = max(rank, 3)
    elif interaction_mode in ("I2.1", "I2.4", "I2.5", "I2.6", "I2.8", "I2.11", "I1.3", "I1.5"):
        rank = max(rank, 2)
    elif interaction_mode in ("I1.1", "I1.4") and not requires_memory and not secondary_dims:
        rank = min(rank, 1)
    return COMPLEXITY_BY_RANK[rank]


def _pick_whitelisted_mode(
    primitive: str,
    rng: random.Random,
    mode_counts: dict[str, int],
    policy: str = "full_21",
    subtype_allowed_modes: list[str] | None = None,
) -> str:
    spec = PRIMITIVE_SPECS.get(primitive)
    allowed = list(spec["allowed_modes"]) if spec else ["I1.3"]
    if subtype_allowed_modes:
        narrowed = [m for m in allowed if m in set(subtype_allowed_modes)]
        if narrowed:
            allowed = narrowed
    if policy == "core_14":
        filtered = [m for m in allowed if m in CORE_14_MODES]
        if filtered:
            allowed = filtered
    allowed.sort(key=lambda m: (mode_counts.get(m, 0), rng.random()))
    chosen = allowed[0]
    mode_counts[chosen] = mode_counts.get(chosen, 0) + 1
    return chosen


def _pick_whitelisted_simulator(
    primitive: str,
    mode: str,
    rng: random.Random,
    sim_counts: dict[str, int],
    user_personality_id: str | None = None,
) -> dict[str, str]:
    """Keep one consistent primary personality per user; single-turn modes get Single-Turn; event modes override only when needed."""
    if mode.startswith("I1."):
        return SINGLE_TURN_SIMULATOR
    spec = PRIMITIVE_SPECS.get(primitive, {})
    allowed_ids = list((spec.get("allowed_simulators") or {}).get(mode) or ["Precise"])
    if user_personality_id and user_personality_id in allowed_ids:
        chosen_id = user_personality_id
    else:
        allowed_ids.sort(key=lambda sid: (sim_counts.get(sid, 0), rng.random()))
        chosen_id = allowed_ids[0]
    sim_counts[chosen_id] = sim_counts.get(chosen_id, 0) + 1
    return SIMULATOR_BY_ID[chosen_id]


def _sample_user_factor_card(persona: dict[str, Any], cfg: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    """Link time_span_days, topology, and Stage A event budget to activity_tier + persona; keep density/ttl/noise orthogonal."""
    ss = cfg["storyline_sampling"]
    tier = str(persona.get("activity_tier") or "medium")
    ttl_lo, ttl_hi = int(ss["ttl_days_range"][0]), int(ss["ttl_days_range"][1])

    span_map = (ss.get("time_span_days_by_tier") or {}).get(tier) or ss["time_span_days_probs"]
    topo_map = dict((ss.get("topology_by_tier") or {}).get(tier) or ss["topology_probs"])
    loc_count = len(persona.get("location_mapping_hidden") or {})
    archetype = str(persona.get("archetype") or "")
    if loc_count >= 3 and any(kw in archetype for kw in ("差旅", "商务", "通勤")):
        if "主线+2条支线" in topo_map:
            topo_map["主线+2条支线"] = float(topo_map["主线+2条支线"]) + 0.2

    tier_bounds = (cfg.get("dataset", {}).get("stage_a_events_by_tier") or {}).get(tier) or [19, 25]
    ev_lo, ev_hi = int(tier_bounds[0]), int(tier_bounds[1])
    target_stage_a = rng.randint(ev_lo, max(ev_lo, ev_hi))

    by_act = cfg.get("memory", {}).get("frequency_bands_by_activity") or {}
    tier_fb = by_act.get(tier) or cfg["memory"]["frequency_bands"]
    resolved_fb = {
        "cold_start": list(tier_fb.get("cold_start", [0, 0])),
        "weak_confirm": list(tier_fb.get("weak_confirm", [1, 2])),
        "high_freq_fastpath": list(tier_fb.get("high_freq_fastpath", [4, 6])),
    }
    return {
        "activity_tier": tier,
        "time_span_days": int(_weighted_choice(rng, span_map)),
        "density": _weighted_choice(rng, ss["density_probs"]),
        "topology": _weighted_choice(rng, topo_map),
        "ttl_days": rng.randint(ttl_lo, ttl_hi),
        "noise_band": _weighted_choice(rng, cfg["ratios"]["noise_band_probs"]),
        "target_stage_a_events": target_stage_a,
        "stage_a_semi_structured_ratio": float(cfg["ratios"].get("stage_a_semi_structured_ratio", 0.3)),
        "frequency_bands": resolved_fb,
        "activity_frequency_profile": dict(tier_fb),
        "e4_enabled": bool(persona.get("e4_enabled", False)),
    }


def _assign_proportional_styles(
    all_built: list[dict[str, Any]],
    eligible_fn,
    labels: tuple[str, ...],
    probs: dict[str, Any],
    rng: random.Random,
    field: str,
) -> None:
    """Assign discrete expression style labels proportionally via largest-remainder quotas."""
    for t in all_built:
        t[field] = None
    pool = [t for t in all_built if eligible_fn(t)]
    rng.shuffle(pool)
    if not pool:
        return
    raw_targets = [(lbl, float(probs.get(lbl, 0.0)) * len(pool)) for lbl in labels]
    counts = {lbl: int(val) for lbl, val in raw_targets}
    rem = len(pool) - sum(counts.values())
    for lbl, _ in sorted(raw_targets, key=lambda kv: kv[1] - int(kv[1]), reverse=True)[:rem]:
        counts[lbl] += 1
    cursor = 0
    for lbl in labels:
        n_lbl = counts.get(lbl, 0)
        for t in pool[cursor : cursor + n_lbl]:
            t[field] = lbl
        cursor += n_lbl


def checkpoint_for_subtype(prim: str, subtype_id: str) -> str:
    spec = PRIMITIVE_SPECS.get(prim, {})
    checkpoint = spec.get("checkpoint_anchor", "StageA_End")
    if subtype_id == "M2_POS_DURING_TTL":
        checkpoint = "During_TTL"
    elif subtype_id == "M2_POS_AFTER_TTL_OR_UPDATE":
        checkpoint = "After_TTL"
    elif subtype_id == "M2_POS_IMPLICIT_MIGRATION":
        checkpoint = "Migration_Promoted"
    elif subtype_id == "M2_NEG_WEAK_FREQ":
        checkpoint = "Migration_Mid"
    elif subtype_id == "M2_NEG_UNMODIFIED_PRESERVE":
        checkpoint = "StageA_End"
    elif subtype_id in ("M1_POS_FREQ_HABIT", "M1_POS_CHITCHAT_CLUE"):
        checkpoint = "Stage1_Freeze"
    elif subtype_id == "F2_POS_ALIAS_SCOPED" or subtype_id == "F2_POS_MULTI_SCENE_ISOLATION":
        checkpoint = "StageA_End"
    elif subtype_id == "F1_POS_QUALITY_FILTER":
        checkpoint = "During_TTL"
    elif prim == "f1_episodic_time_quality_ref":
        checkpoint = "After_TTL"
    return checkpoint


def allocate_tasks_for_dataset(
    personas: list[dict[str, Any]],
    cfg: dict[str, Any],
    registry: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Reverse-allocate Stage B tasks enforcing primitive whitelist, <=1 dup/user, and 2-modality mix."""
    seed = int(cfg["seed"])
    rng = random.Random(seed)
    ds_cfg = cfg["dataset"]
    ratios = cfg["ratios"]

    assigned_personas = assign_user_splits(
        personas, ds_cfg["split_ratios"], ds_cfg["e4_user_ratio"], seed
    )
    for p in assigned_personas:
        fc = _sample_user_factor_card(p, cfg, rng)
        p["sample_factor_card"] = fc
        p["noise_band"] = fc["noise_band"]

    active_dims = [
        d for d in registry["minimal_dimensions"]
        if d.get("enabled", True) and d.get("evaluatable_in_stage_b", True)
    ]
    if not active_dims:
        raise ValueError("No enabled Stage B dimensions in effective registry.")

    dim_by_code = {d["code"]: d for d in active_dims}
    non_e4_dims = [d for d in active_dims if d["code"] != "E4"]
    e4_dim = dim_by_code.get("E4")

    min_s = int(ds_cfg["sessions_per_user"]["min"])
    max_s = int(ds_cfg["sessions_per_user"]["max"])
    user_budgets: dict[str, int] = {}
    for p in assigned_personas:
        tier = p["activity_tier"]
        user_budgets[p["persona_id"]] = min_s if tier == "short" else (max_s if tier == "long" else (min_s + max_s) // 2)
    total_regular = sum(user_budgets.values())

    # Allocate balanced dimension counts with pos/neg coverage per dimension.
    dim_weights = {d["code"]: max(0.1, float(d.get("quota_weight", 1.0))) for d in non_e4_dims}
    w_sum = sum(dim_weights.values())
    dim_counts = largest_remainder_counts(total_regular, {k: v / w_sum for k, v in dim_weights.items()})

    target_pos = int(round(total_regular * float(ratios["positive_ratio"])))
    stubs: list[tuple[str, str, str]] = []
    pos_rem = target_pos
    tot_rem = total_regular
    for d in non_e4_dims:
        code = d["code"]
        cnt = dim_counts.get(code, 0)
        if cnt == 0:
            continue
        p_cnt = int(round(cnt * (pos_rem / max(tot_rem, 1))))
        if cnt >= 2:
            p_cnt = max(1, min(cnt - 1, p_cnt))
        n_cnt = cnt - p_cnt
        pos_rem -= p_cnt
        tot_rem -= cnt
        if code == "F2" and p_cnt >= 2:
            per_cnt = max(1, p_cnt // 2)
            alias_cnt = p_cnt - per_cnt
            stubs.extend([(code, "positive", d["positive_primitive"])] * alias_cnt)
            stubs.extend([(code, "positive", "f2_periodic_schedule_restore")] * per_cnt)
        else:
            stubs.extend([(code, "positive", d["positive_primitive"])] * p_cnt)
        stubs.extend([(code, "negative", d["negative_primitive"])] * n_cnt)
    rng.shuffle(stubs)

    # Distribute stubs across users while strictly preventing duplicate primitives per user (<= 1).
    tasks_by_user: dict[str, list[dict[str, Any]]] = {p["persona_id"]: [] for p in assigned_personas}
    used_prims_by_user: dict[str, set[str]] = {p["persona_id"]: set() for p in assigned_personas}
    raw_assignments: dict[str, list[tuple[str, str, str]]] = {p["persona_id"]: [] for p in assigned_personas}

    persona_e4_map = {p["persona_id"]: bool(p.get("e4_enabled")) for p in assigned_personas}
    for code, pol, prim in stubs:
        eligible = [
            p["persona_id"]
            for p in assigned_personas
            if len(raw_assignments[p["persona_id"]]) < user_budgets[p["persona_id"]]
            and prim not in used_prims_by_user[p["persona_id"]]
        ]
        if not eligible:
            eligible = [
                p["persona_id"]
                for p in assigned_personas
                if len(raw_assignments[p["persona_id"]]) < user_budgets[p["persona_id"]]
            ]
        # Prefer routing regular F3 probes to non-E4 users first so E4 users cleanly own E4_POS/E4_NEG without collision.
        prefer_non_e4 = prim in ("f3_procedural_clarify_and_route", "f3_forbidden_boundary_no_overapply")
        eligible.sort(
            key=lambda uid: (
                1 if (prefer_non_e4 and persona_e4_map.get(uid)) else 0,
                len(raw_assignments[uid]),
                rng.random(),
            )
        )
        chosen_uid = eligible[0]
        raw_assignments[chosen_uid].append((code, pol, prim))
        used_prims_by_user[chosen_uid].add(prim)

    # Global counters for balanced mode, simulator, subtype, composite, modality, and typo sampling.
    all_subtypes = load_eval_subtypes()
    subtype_cursors: dict[tuple[str, str], int] = {}
    mode_counts: dict[str, int] = {}
    sim_counts: dict[str, int] = {}
    all_built: list[dict[str, Any]] = []
    persona_by_id = {p["persona_id"]: p for p in assigned_personas}

    def _next_subtype(prim_name: str, pol_name: str, exp_id: str | None = None) -> dict[str, Any] | None:
        pool = subtypes_for_primitive(prim_name, pol_name, all_subtypes)
        if not pool:
            return None
        if exp_id:
            exact = next((r for r in pool if r["subtype_id"].endswith(f"_{exp_id}")), None)
            if exact is not None:
                return exact
        key = (prim_name, pol_name)
        idx = subtype_cursors.get(key, 0)
        subtype_cursors[key] = idx + 1
        return pool[idx % len(pool)]

    mode_policy = str(ratios.get("interaction_mode_coverage_policy", "full_21"))
    for p in assigned_personas:
        uid = p["persona_id"]
        u_pers_id = (p.get("communication_personality") or {}).get("id")
        u_exp = select_procedural_experience(uid)
        for seq_i, (code, pol, prim) in enumerate(raw_assignments[uid], 1):
            dim = dim_by_code[code]
            spec = PRIMITIVE_SPECS.get(prim, {})
            sub_row = _next_subtype(prim, pol, exp_id=u_exp["exp_id"] if prim.startswith("f3_") else None)
            subtype_id = sub_row["subtype_id"] if sub_row else f"{code}_{'POS' if pol == 'positive' else 'NEG'}_DEFAULT"
            subtype_cn = sub_row["subtype_cn"] if sub_row else dim.get("name", code)
            req_mem = bool(sub_row["requires_memory"]) if sub_row and "requires_memory" in sub_row else bool(spec.get("requires_memory", dim.get("default_requires_memory", True)))
            sub_modes = sub_row.get("allowed_modes") if sub_row else None
            mode = _pick_whitelisted_mode(prim, rng, mode_counts, policy=mode_policy, subtype_allowed_modes=sub_modes)
            sim_p = _pick_whitelisted_simulator(prim, mode, rng, sim_counts, user_personality_id=u_pers_id)
            checkpoint = checkpoint_for_subtype(prim, subtype_id)
            opt_rate = float(ratios.get("optional_user_input_rate", 0.22))
            include_optional = (
                mode in ("I1.1", "I1.2")
                and prim in ("i1_exact_and_concurrent_parse", "m3_irrelevant_frr_nir_guard", "i1_negation_protect_and_tradeoff", "f3_forbidden_boundary_no_overapply")
                and rng.random() < opt_rate
            )

            task = {
                "task_id": f"{uid}_T{seq_i:02d}_{code}_{'POS' if pol == 'positive' else 'NEG'}",
                "persona_id": uid,
                "partition": p["partition"],
                "primary_tag": code,
                "secondary_tags": [],
                "is_composite": False,
                "polarity": pol,
                "subtype_id": subtype_id,
                "subtype_cn": subtype_cn,
                "requires_memory": req_mem,
                "expected_interaction_mode": mode,
                "primitive": prim,
                "frequency_band": spec.get("frequency_band", "cold_start"),
                "checkpoint_anchor": checkpoint,
                "input_modality": "natural_language",
                "typo_variant_enabled": False,
                "include_optional_kqi": include_optional,
                "simulator_persona": sim_p,
                "is_e4_heldout": False,
                "e4_stage_pair": None,
            }
            tasks_by_user[uid].append(task)
            all_built.append(task)

        if p["e4_enabled"] and e4_dim is not None:
            n_e4 = int(ds_cfg.get("e4_probes_per_user", 2))
            for e_i in range(n_e4):
                pol = "positive" if e_i % 2 == 0 else "negative"
                prim = e4_dim["positive_primitive"] if pol == "positive" else e4_dim["negative_primitive"]
                spec = PRIMITIVE_SPECS[prim]
                sub_row = _next_subtype(prim, pol, exp_id=u_exp["exp_id"])
                subtype_id = sub_row["subtype_id"] if sub_row else f"E4_{'POS' if pol == 'positive' else 'NEG'}_{u_exp['exp_id']}"
                subtype_cn = sub_row["subtype_cn"] if sub_row else f"留出净增益：{u_exp['short_label']}"
                mode = _pick_whitelisted_mode(prim, rng, mode_counts, policy=mode_policy, subtype_allowed_modes=sub_row.get("allowed_modes") if sub_row else None)
                sim_p = _pick_whitelisted_simulator(prim, mode, rng, sim_counts, user_personality_id=u_pers_id)
                task = {
                    "task_id": f"{uid}_E4_{e_i + 1:02d}_{'POS' if pol == 'positive' else 'NEG'}",
                    "persona_id": uid,
                    "partition": p["partition"],
                    "primary_tag": "E4",
                    "secondary_tags": ["F3"],
                    "is_composite": True,
                    "polarity": pol,
                    "subtype_id": subtype_id,
                    "subtype_cn": subtype_cn,
                    "requires_memory": bool(spec["requires_memory"]),
                    "expected_interaction_mode": mode,
                    "primitive": prim,
                    "frequency_band": spec["frequency_band"],
                    "checkpoint_anchor": spec["checkpoint_anchor"],
                    "input_modality": "natural_language",
                    "typo_variant_enabled": False,
                    "simulator_persona": sim_p,
                    "is_e4_heldout": True,
                    "e4_stage_pair": ["Stage1_Freeze", "StageA_End"],
                }
                tasks_by_user[uid].append(task)
                all_built.append(task)

    # Assign composite secondary tags cleanly to hit target composite_ratio on non-rule tasks.
    target_comp = int(round(len(all_built) * float(ratios["composite_ratio"])))
    already_comp = sum(1 for t in all_built if t["is_composite"])
    comp_candidates = [
        t for t in all_built
        if not t["is_composite"] and t["expected_interaction_mode"] not in ("I1.4",)
    ]
    rng.shuffle(comp_candidates)
    for t in comp_candidates[: max(0, target_comp - already_comp)]:
        pool = [c for c in COMPATIBLE_SECONDARIES.get(t["primary_tag"], []) if c in dim_by_code and c != t["primary_tag"]]
        if pool:
            t["secondary_tags"] = [rng.choice(pool)]
            t["is_composite"] = True

    # Assign 2-modality input distribution: semi_structured_3gpp_opt1 strictly restricted to deterministic
    # single-turn / consolidated-memory tasks (I1.1 / I1.2 / I1.3) AFTER early-memory Stage1_Freeze.
    opt1_prob = float(ratios["input_modality_probs"].get("semi_structured_3gpp_opt1", 0.3))
    target_opt1 = int(round(len(all_built) * opt1_prob))
    opt1_eligible = [
        t for t in all_built
        if "semi_structured_3gpp_opt1" in PRIMITIVE_SPECS.get(t["primitive"], {}).get("allowed_modalities", [])
        and str(t.get("expected_interaction_mode") or "") in ("I1.1", "I1.2", "I1.3")
        and str(t.get("checkpoint_anchor") or "StageA_End") != "Stage1_Freeze"
    ]
    rng.shuffle(opt1_eligible)
    for t in opt1_eligible[: min(target_opt1, len(opt1_eligible))]:
        t["input_modality"] = "semi_structured_3gpp_opt1"

    # Controlled Table 2 typo injection on natural_language executable probes only.
    typo_rate = float(ratios.get("typo_variant_rate", 0.08))
    nl_typo_pool = [
        t for t in all_built
        if t["input_modality"] == "natural_language"
        and t["expected_interaction_mode"] not in ("I1.4", "I1.5", "I2.11")
    ]
    target_typo = max(1 if (typo_rate > 0 and nl_typo_pool) else 0, int(round(len(all_built) * typo_rate)))
    rng.shuffle(nl_typo_pool)
    for t in nl_typo_pool[: min(target_typo, len(nl_typo_pool))]:
        t["typo_variant_enabled"] = True

    # Controlled optional KQI inclusion across tasks whose Turn 1 explicitly states KQI specs.
    opt_rate = float(ratios.get("optional_user_input_rate", 0.22))
    opt_pool = [
        t for t in all_built
        if (
            t["expected_interaction_mode"] in ("I1.1", "I1.2")
            and t["primitive"] in (
                "i1_exact_and_concurrent_parse",
                "m3_irrelevant_frr_nir_guard",
                "i1_negation_protect_and_tradeoff",
                "f3_forbidden_boundary_no_overapply",
                "e4_stage_gain_counterexample",
            )
        )
        or (
            t["primitive"] in (
                "f3_procedural_clarify_and_route",
                "e4_stage_gain_generalize",
                "f3_forbidden_boundary_no_overapply",
                "e4_stage_gain_counterexample",
            )
        )
    ]
    for t in all_built:
        t["include_optional_kqi"] = False
    rng.shuffle(opt_pool)
    target_opt = max(1 if (opt_rate > 0 and opt_pool) else 0, int(round(len(opt_pool) * opt_rate)))
    for t in opt_pool[: min(target_opt, len(opt_pool))]:
        t["include_optional_kqi"] = True

    # Controlled time-window, speech-act, and KQI phrasing style assignment across eligible NL probes.
    style_probs = ratios.get("time_expr_style_probs") or {
        "colloquial_cn_clock": 0.35,
        "digital_24h_range": 0.30,
        "start_plus_duration": 0.20,
        "relative_lead_plus_duration": 0.15,
    }
    _assign_proportional_styles(
        all_built, task_supports_time_style, TIME_EXPR_STYLES, style_probs, rng, "time_expr_style"
    )
    act_probs = ratios.get("speech_act_style_probs") or {
        "direct_command": 0.35,
        "polite_consult": 0.25,
        "context_complaint_lead": 0.20,
        "concise_shorthand": 0.20,
    }
    _assign_proportional_styles(
        all_built, task_supports_speech_act, SPEECH_ACT_STYLES, act_probs, rng, "speech_act_style"
    )
    kqi_probs = ratios.get("kqi_expr_style_probs") or {
        "numeric_standard": 0.40,
        "colloquial_units": 0.35,
        "experience_first": 0.25,
    }
    _assign_proportional_styles(
        all_built, task_supports_kqi_style, KQI_EXPR_STYLES, kqi_probs, rng, "kqi_expr_style"
    )

    # Global round-robin assignment across ALL configured habit phrases so every batch hits max phrase coverage.
    habit_pool_cfg = extract_habit_phrases(cfg)
    habit_tasks = [
        t for t in all_built
        if t["input_modality"] == "natural_language"
        and t.get("primitive") in (
            "m1_preference_promotion",
            "f2_alias_and_scoped_pref",
            "f2_periodic_schedule_restore",
            "m2_ttl_and_explicit_update",
            "m3_targeted_memory_retrieval",
        )
    ]
    for t in all_built:
        t["assigned_habit_phrase"] = None
    for idx_h, t in enumerate(habit_tasks):
        t["assigned_habit_phrase"] = habit_pool_cfg[idx_h % len(habit_pool_cfg)]

    # Controlled personalized-alias reuse on eligible non-cold-start NL memory tasks.
    alias_rate = float(ratios.get("personalized_alias_reuse_rate", 0.30))
    alias_pool = [
        t for t in all_built
        if t["input_modality"] == "natural_language"
        and not t.get("typo_variant_enabled")
        and t.get("checkpoint_anchor") != "Stage1_Freeze"
        and t.get("frequency_band") != "cold_start"
        and t.get("primitive") in (
            "m1_preference_promotion",
            "m3_targeted_memory_retrieval",
            "f1_episodic_time_quality_ref",
            "i1_exact_and_concurrent_parse",
            "i1_negation_protect_and_tradeoff",
            "f3_procedural_clarify_and_route",
        )
    ]
    for t in all_built:
        t["prefer_personalized_alias"] = False
    rng.shuffle(alias_pool)
    target_alias = int(round(len(alias_pool) * alias_rate))
    for t in alias_pool[: min(target_alias, len(alias_pool))]:
        t["prefer_personalized_alias"] = True

    # Compute final complexity tier & update per-user sample_factor_card summary.
    for t in all_built:
        dim = dim_by_code[t["primary_tag"]]
        sec_dims = [dim_by_code[c] for c in t["secondary_tags"] if c in dim_by_code]
        t["complexity_tier"] = compute_complexity_tier(
            dim, t["polarity"], sec_dims, t["expected_interaction_mode"], t["requires_memory"], t["primitive"]
        )

    for uid, u_tasks in tasks_by_user.items():
        fc = persona_by_id[uid]["sample_factor_card"]
        fc["input_modality_counts"] = {
            "natural_language": sum(1 for t in u_tasks if t["input_modality"] == "natural_language"),
            "semi_structured_3gpp_opt1": sum(1 for t in u_tasks if t["input_modality"] == "semi_structured_3gpp_opt1"),
        }
        fc["time_expr_style_counts"] = {
            s: sum(1 for t in u_tasks if t.get("time_expr_style") == s)
            for s in TIME_EXPR_STYLES
            if any(t.get("time_expr_style") == s for t in u_tasks)
        }
        fc["speech_act_style_counts"] = {
            s: sum(1 for t in u_tasks if t.get("speech_act_style") == s)
            for s in SPEECH_ACT_STYLES
            if any(t.get("speech_act_style") == s for t in u_tasks)
        }
        fc["typo_variant_cases"] = [t["task_id"] for t in u_tasks if t["typo_variant_enabled"]]
        fc["stage_b_count"] = len(u_tasks)

    summary = summarize_allocation(assigned_personas, tasks_by_user)
    logger.info(
        "Allocated %d tasks across %d personas (mem=%.1f%%, pos=%.1f%%, opt1=%.1f%%, typos=%d)",
        summary["total_tasks"],
        len(assigned_personas),
        summary["actual_ratios"]["requires_memory_ratio"] * 100,
        summary["actual_ratios"]["positive_ratio"] * 100,
        summary["actual_ratios"]["semi_structured_3gpp_opt1_ratio"] * 100,
        sum(1 for t in all_built if t["typo_variant_enabled"]),
    )
    return assigned_personas, tasks_by_user, summary


def summarize_allocation(
    personas: list[dict[str, Any]],
    tasks_by_user: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Compute allocation statistics across dimensions, splits, ratios, modalities, and modes."""
    all_tasks = [t for ts in tasks_by_user.values() for t in ts]
    total = max(len(all_tasks), 1)
    split_users: dict[str, int] = {}
    for p in personas:
        split_users[p["partition"]] = split_users.get(p["partition"], 0) + 1

    dim_primary: dict[str, dict[str, int]] = {}
    dim_all: dict[str, int] = {}
    modes: dict[str, int] = {}
    tiers_by_split: dict[str, dict[str, int]] = {}
    freq_counts: dict[str, int] = {}
    mod_counts: dict[str, int] = {}
    style_counts: dict[str, int] = {}
    act_counts: dict[str, int] = {}

    for t in all_tasks:
        pt = t["primary_tag"]
        dim_primary.setdefault(pt, {"positive": 0, "negative": 0, "total": 0})
        dim_primary[pt][t["polarity"]] += 1
        dim_primary[pt]["total"] += 1
        for tag in [pt] + list(t.get("secondary_tags") or []):
            dim_all[tag] = dim_all.get(tag, 0) + 1
        m = t["expected_interaction_mode"]
        modes[m] = modes.get(m, 0) + 1
        sp = t["partition"]
        tiers_by_split.setdefault(sp, {"rule": 0, "small_model": 0, "large_model": 0})
        tiers_by_split[sp][t["complexity_tier"]] += 1
        fb = t.get("frequency_band", "cold_start")
        freq_counts[fb] = freq_counts.get(fb, 0) + 1
        im = t.get("input_modality", "natural_language")
        mod_counts[im] = mod_counts.get(im, 0) + 1
        ts = t.get("time_expr_style")
        if ts:
            style_counts[ts] = style_counts.get(ts, 0) + 1
        sa = t.get("speech_act_style")
        if sa:
            act_counts[sa] = act_counts.get(sa, 0) + 1

    return {
        "total_users": len(personas),
        "total_tasks": len(all_tasks),
        "split_user_counts": split_users,
        "e4_user_count": sum(1 for p in personas if p.get("e4_enabled")),
        "actual_ratios": {
            "requires_memory_ratio": round(sum(1 for t in all_tasks if t["requires_memory"]) / total, 4),
            "positive_ratio": round(sum(1 for t in all_tasks if t["polarity"] == "positive") / total, 4),
            "composite_ratio": round(sum(1 for t in all_tasks if t["is_composite"]) / total, 4),
            "semi_structured_3gpp_opt1_ratio": round(mod_counts.get("semi_structured_3gpp_opt1", 0) / total, 4),
            "natural_language_ratio": round(mod_counts.get("natural_language", 0) / total, 4),
        },
        "input_modality_counts": mod_counts,
        "time_expr_style_counts": style_counts,
        "speech_act_style_counts": act_counts,
        "frequency_band_counts": freq_counts,
        "dimension_primary_counts": dim_primary,
        "dimension_expanded_counts": dim_all,
        "interaction_mode_counts": modes,
        "complexity_by_split": tiers_by_split,
    }


def make_refill_task(
    persona: dict[str, Any],
    dim: dict[str, Any],
    polarity: str,
    seq_num: int,
    seed: int,
) -> dict[str, Any]:
    """Create one targeted refill task strictly obeying PRIMITIVE_SPECS whitelist."""
    rng = random.Random(int(hashlib.sha256(f"{seed}:{persona['persona_id']}:{dim['code']}:{seq_num}".encode()).hexdigest()[:8], 16))
    prim = dim["positive_primitive"] if polarity == "positive" else dim["negative_primitive"]
    spec = PRIMITIVE_SPECS.get(prim, {})
    req_mem = bool(spec.get("requires_memory", dim.get("default_requires_memory", True)))
    mode = rng.choice(spec.get("allowed_modes") or ["I1.3"])
    sim_ids = (spec.get("allowed_simulators") or {}).get(mode) or ["Precise"]
    sim = SIMULATOR_BY_ID[rng.choice(sim_ids)]
    tier = compute_complexity_tier(dim, polarity, [], mode, req_mem, prim)
    return {
        "task_id": f"{persona['persona_id']}_RF{seq_num:02d}_{dim['code']}_{'POS' if polarity == 'positive' else 'NEG'}",
        "persona_id": persona["persona_id"],
        "partition": persona["partition"],
        "primary_tag": dim["code"],
        "secondary_tags": [],
        "is_composite": False,
        "polarity": polarity,
        "requires_memory": req_mem,
        "expected_interaction_mode": mode,
        "complexity_tier": tier,
        "primitive": prim,
        "frequency_band": spec.get("frequency_band", "cold_start"),
        "checkpoint_anchor": spec.get("checkpoint_anchor", "StageA_End"),
        "input_modality": "natural_language",
        "typo_variant_enabled": False,
        "simulator_persona": sim,
        "is_e4_heldout": dim["code"] == "E4",
        "e4_stage_pair": ["Stage1_Freeze", "StageA_End"] if dim["code"] == "E4" else None,
        "is_refill": True,
    }
