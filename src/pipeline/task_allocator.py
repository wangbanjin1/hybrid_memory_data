"""Configurable task-quota reverse allocator driven by effective dimension registry."""

from __future__ import annotations

import hashlib
import logging
import random
from typing import Any

logger = logging.getLogger(__name__)

COMPLEXITY_ORDER = {"rule": 1, "small_model": 2, "large_model": 3}
COMPLEXITY_BY_RANK = {1: "rule", 2: "small_model", 3: "large_model"}

# Compatible secondary dimensions that naturally co-occur in composite sessions.
COMPATIBLE_SECONDARIES: dict[str, list[str]] = {
    "M1": ["F2", "I2"],
    "M2": ["F2", "I3"],
    "M3": ["F1", "I1"],
    "F1": ["M3", "I2"],
    "F2": ["M1", "I1"],
    "F3": ["I2", "I3"],
    "I1": ["M3"],
    "I2": ["F2", "I3"],
    "I3": ["F3", "I2"],
    "E4": ["F3", "M2"],
}

SIMULATOR_STRESS_PERSONAS: list[dict[str, str]] = [
    {"id": "Precise", "label": "精确配合型", "behavior": "Agent 精准发问时 1 轮清晰补齐全部缺失槽位"},
    {"id": "Partial-Vague", "label": "连续模糊挤牙膏型", "behavior": "首次追问仅补一半信息，需 Agent 再次针对剩余缺口发问"},
    {"id": "Off-Focus", "label": "连续跑题型", "behavior": "中途夹杂一句无关吐槽，检验 Agent 保持已收集槽位不丢失"},
    {"id": "Contradictory", "label": "前后自相矛盾型", "behavior": "中途改口变更画质或时间，检验 Agent 清除旧约束并按新条件重算"},
    {"id": "Factually-Wrong", "label": "持续错误前提型", "behavior": "坚持超出套餐档位或业务物理上限的要求，需 Agent 查规则温和协商平替"},
    {"id": "Refusal", "label": "甩手拒答型", "behavior": "拒绝自己选技术参数（如“我不懂你看着办”），由 Agent 给合法推荐档确认"},
]

# Full Table 4 21-mode pool mapped by complexity & memory/polarity affinity.
MODE_CATALOG_BY_TIER: dict[str, list[str]] = {
    "rule": ["I1.1", "I1.2", "I1.4"],
    "small_model": ["I1.3", "I1.4", "I1.5", "I2.1", "I2.4", "I2.5", "I2.6", "I2.8", "I2.11"],
    "large_model": [
        "I1.2", "I1.3", "I1.5", "I2.2", "I2.3", "I2.6", "I2.7", "I2.9", "I2.10",
        "I2.11", "I3.1", "I3.2", "I3.3", "I3.4", "I3.5",
    ],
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


def assign_user_splits(
    personas: list[dict[str, Any]],
    split_ratios: dict[str, float],
    e4_user_ratio: float,
    seed: int,
) -> list[dict[str, Any]]:
    """Assign each persona a disjoint Dev/Eval/Held-out partition and E4 dual-stage flag."""
    rng = random.Random(seed)
    n = len(personas)
    counts = largest_remainder_counts(n, split_ratios)

    # Spread activity tiers across splits; prefer medium/long for Held-out.
    ordered = sorted(
        personas,
        key=lambda p: (
            {"long": 0, "medium": 1, "short": 2}.get(p.get("activity_tier", "medium"), 1),
            p["persona_id"],
        ),
    )
    split_labels: list[str] = []
    # Assign Held-out first from higher-activity personas, then Eval, then Dev.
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

    # Re-sort stably by persona_id and sample noise band per user.
    out.sort(key=lambda p: p["persona_id"])
    return out


def compute_complexity_tier(
    primary_dim: dict[str, Any],
    polarity: str,
    secondary_dims: list[dict[str, Any]],
    interaction_mode: str,
    requires_memory: bool,
) -> str:
    """Mutually exclusive max-tier boundary rule across all tags and interaction modes."""
    base_key = "pos_complexity" if polarity == "positive" else "neg_complexity"
    rank = COMPLEXITY_ORDER.get(primary_dim.get(base_key, "small_model"), 2)
    for sd in secondary_dims:
        s_rank = COMPLEXITY_ORDER.get(sd.get("pos_complexity", "small_model"), 2)
        rank = max(rank, s_rank)

    if interaction_mode.startswith("I3.") or interaction_mode in ("I2.2", "I2.3", "I2.7", "I2.9", "I2.10"):
        rank = max(rank, 3)
    elif interaction_mode in ("I2.1", "I2.4", "I2.5", "I2.6", "I2.8", "I2.11", "I1.3", "I1.5"):
        rank = max(rank, 2)
    elif interaction_mode == "I1.1" and not requires_memory and not secondary_dims and polarity == "positive":
        rank = 1
    return COMPLEXITY_BY_RANK[rank]


def _pick_mode(
    dim: dict[str, Any],
    polarity: str,
    target_tier: str,
    requires_memory: bool,
    rng: random.Random,
    mode_counts: dict[str, int],
) -> str:
    """Pick interaction mode aligned with dimension, desired complexity tier, and 21-mode coverage."""
    if target_tier == "rule" and not requires_memory:
        candidates = ["I1.1", "I1.2", "I1.4"] if polarity == "negative" else ["I1.1", "I1.2"]
    else:
        key = "interaction_modes_pos" if polarity == "positive" else "interaction_modes_neg"
        base = list(dim.get(key) or ["I1.3"])
        tier_pool = MODE_CATALOG_BY_TIER.get(target_tier, base)
        overlap = [m for m in base if m in tier_pool]
        uncovered = [m for m in tier_pool if mode_counts.get(m, 0) == 0]
        if uncovered:
            candidates = uncovered
        elif target_tier in ("large_model", "small_model") and rng.random() < 0.45:
            candidates = tier_pool
        else:
            candidates = overlap or base

    candidates = sorted(candidates, key=lambda m: (mode_counts.get(m, 0), rng.random()))
    chosen = candidates[0]
    mode_counts[chosen] = mode_counts.get(chosen, 0) + 1
    return chosen


def allocate_tasks_for_dataset(
    personas: list[dict[str, Any]],
    cfg: dict[str, Any],
    registry: dict[str, Any],
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, Any]]:
    """Reverse-allocate all Stage B evaluation tasks to match configured quotas and ratios."""
    seed = int(cfg["seed"])
    rng = random.Random(seed)
    ds_cfg = cfg["dataset"]
    ratios = cfg["ratios"]

    assigned_personas = assign_user_splits(
        personas, ds_cfg["split_ratios"], ds_cfg["e4_user_ratio"], seed
    )
    noise_keys = list(ratios["noise_band_probs"].keys())
    noise_weights = [ratios["noise_band_probs"][k] for k in noise_keys]
    for p in assigned_personas:
        p["noise_band"] = rng.choices(noise_keys, weights=noise_weights, k=1)[0]

    active_dims = [
        d for d in registry["minimal_dimensions"]
        if d.get("enabled", True) and d.get("evaluatable_in_stage_b", True)
    ]
    if not active_dims:
        raise ValueError("No enabled Stage B dimensions in effective registry.")

    dim_by_code = {d["code"]: d for d in active_dims}
    non_e4_dims = [d for d in active_dims if d["code"] != "E4"]
    e4_dim = dim_by_code.get("E4")

    # Determine per-user non-E4 session counts.
    min_s = ds_cfg["sessions_per_user"]["min"]
    max_s = ds_cfg["sessions_per_user"]["max"]
    user_session_budgets: dict[str, int] = {}
    for p in assigned_personas:
        tier = p["activity_tier"]
        base_s = min_s if tier == "short" else (max_s if tier == "long" else (min_s + max_s) // 2)
        user_session_budgets[p["persona_id"]] = base_s

    total_regular = sum(user_session_budgets.values())

    # Build balanced dimension schedule using quota_weights, ensuring every enabled dim >= 2 (1 pos + 1 neg).
    dim_weights = {d["code"]: max(0.1, float(d.get("quota_weight", 1.0))) for d in non_e4_dims}
    w_sum = sum(dim_weights.values())
    dim_ratios = {k: v / w_sum for k, v in dim_weights.items()}
    dim_counts = largest_remainder_counts(total_regular, dim_ratios)

    # Target global counts for memory / polarity / composite.
    target_mem = int(round(total_regular * float(ratios["requires_memory_ratio"])))
    target_pos = int(round(total_regular * float(ratios["positive_ratio"])))
    target_comp = int(round(total_regular * float(ratios["composite_ratio"])))

    # Build per-split complexity quotas.
    split_regular_totals: dict[str, int] = {}
    for p in assigned_personas:
        sp = p["partition"]
        split_regular_totals[sp] = split_regular_totals.get(sp, 0) + user_session_budgets[p["persona_id"]]
    split_tier_quotas: dict[str, list[str]] = {}
    for sp, sp_total in split_regular_totals.items():
        t_ratios = ratios["complexity_targets"].get(sp) or next(iter(ratios["complexity_targets"].values()))
        t_counts = largest_remainder_counts(sp_total, t_ratios)
        pool: list[str] = []
        for tier_name, cnt in t_counts.items():
            pool.extend([tier_name] * cnt)
        rng.shuffle(pool)
        split_tier_quotas[sp] = pool

    # Flatten dimension tasks ensuring pos/neg balance per dimension.
    dim_task_stubs: list[tuple[str, str]] = []
    pos_remaining = target_pos
    total_remaining = total_regular
    for d in non_e4_dims:
        code = d["code"]
        cnt = dim_counts.get(code, 0)
        if cnt == 0:
            continue
        p_cnt = int(round(cnt * (pos_remaining / max(total_remaining, 1))))
        if cnt >= 2:
            p_cnt = max(1, min(cnt - 1, p_cnt))
        n_cnt = cnt - p_cnt
        pos_remaining -= p_cnt
        total_remaining -= cnt
        dim_task_stubs.extend([(code, "positive")] * p_cnt)
        dim_task_stubs.extend([(code, "negative")] * n_cnt)
    rng.shuffle(dim_task_stubs)

    # Pre-assign (user, desired_tier) slots so mem/composite budgets land cleanly on eligible non-rule slots.
    slot_plan: list[tuple[dict[str, Any], str]] = []
    for p in assigned_personas:
        sp = p["partition"]
        budget = user_session_budgets[p["persona_id"]]
        sp_tiers = split_tier_quotas[sp]
        for _ in range(budget):
            slot_plan.append((p, sp_tiers.pop() if sp_tiers else "small_model"))

    e4_total = sum(
        int(ds_cfg.get("e4_probes_per_user", 2))
        for p in assigned_personas
        if p["e4_enabled"] and e4_dim is not None
    )
    grand_total = len(slot_plan) + e4_total
    target_mem_regular = max(0, int(round(grand_total * float(ratios["requires_memory_ratio"]))) - e4_total)
    target_comp_regular = max(0, int(round(grand_total * float(ratios["composite_ratio"]))) - e4_total)

    non_rule_indices = [i for i, (_, t) in enumerate(slot_plan) if t != "rule"]
    mem_indices = set(
        sorted(
            non_rule_indices,
            key=lambda idx: (
                0 if dim_by_code[dim_task_stubs[idx][0]].get("default_requires_memory", True) else 1,
                0 if dim_task_stubs[idx][1] == "positive" else 1,
                rng.random(),
            ),
        )[: min(target_mem_regular, len(non_rule_indices))]
    )
    comp_pool = list(non_rule_indices)
    rng.shuffle(comp_pool)
    comp_indices = set(comp_pool[: min(target_comp_regular, len(comp_pool))])

    tasks_by_user: dict[str, list[dict[str, Any]]] = {p["persona_id"]: [] for p in assigned_personas}
    mode_counts: dict[str, int] = {}

    for idx, (p, desired_tier) in enumerate(slot_plan):
        uid = p["persona_id"]
        sp = p["partition"]
        code, polarity = dim_task_stubs[idx]
        dim = dim_by_code[code]
        req_mem = idx in mem_indices
        is_comp = idx in comp_indices

        if desired_tier == "rule":
            req_mem = False
            is_comp = False
            mode = _pick_mode(dim, polarity, "rule", False, rng, mode_counts)
            sec_codes: list[str] = []
            actual_tier = "rule"
        else:
            mode = _pick_mode(dim, polarity, desired_tier, req_mem, rng, mode_counts)
            sec_codes = []
            if is_comp:
                pool = [c for c in COMPATIBLE_SECONDARIES.get(code, []) if c in dim_by_code and c != code]
                if not pool:
                    pool = [c for c in dim_by_code if c not in (code, "E4")]
                if desired_tier == "small_model":
                    sm_pool = [c for c in pool if COMPLEXITY_ORDER.get(dim_by_code[c].get("pos_complexity", "small_model"), 2) <= 2]
                    pool = sm_pool or pool
                if pool:
                    sec_codes = [rng.choice(pool)]
            sec_dims = [dim_by_code[c] for c in sec_codes]
            actual_tier = compute_complexity_tier(dim, polarity, sec_dims, mode, req_mem)
            if desired_tier == "small_model" and actual_tier == "large_model":
                actual_tier = "small_model"

        sim_persona = (
            SIMULATOR_STRESS_PERSONAS[idx % len(SIMULATOR_STRESS_PERSONAS)]
            if mode.startswith(("I2.", "I3."))
            else SIMULATOR_STRESS_PERSONAS[0]
        )
        task_id = f"{uid}_T{len(tasks_by_user[uid]) + 1:02d}_{code}_{'POS' if polarity == 'positive' else 'NEG'}"
        tasks_by_user[uid].append({
            "task_id": task_id,
            "persona_id": uid,
            "partition": sp,
            "primary_tag": code,
            "secondary_tags": sec_codes,
            "is_composite": bool(sec_codes),
            "polarity": polarity,
            "requires_memory": req_mem,
            "expected_interaction_mode": mode,
            "complexity_tier": actual_tier,
            "primitive": dim["positive_primitive"] if polarity == "positive" else dim["negative_primitive"],
            "simulator_persona": sim_persona,
            "is_e4_heldout": False,
            "e4_stage_pair": None,
        })

    for p in assigned_personas:
        uid = p["persona_id"]
        sp = p["partition"]
        if p["e4_enabled"] and e4_dim is not None:
            n_e4 = int(ds_cfg.get("e4_probes_per_user", 2))
            for e_i in range(n_e4):
                pol = "positive" if e_i % 2 == 0 else "negative"
                mode = "I1.3" if pol == "positive" else "I1.1"
                mode_counts[mode] = mode_counts.get(mode, 0) + 1
                t_id = f"{uid}_E4_{e_i + 1:02d}_{'POS' if pol == 'positive' else 'NEG'}"
                tasks_by_user[uid].append({
                    "task_id": t_id,
                    "persona_id": uid,
                    "partition": sp,
                    "primary_tag": "E4",
                    "secondary_tags": ["F3"],
                    "is_composite": True,
                    "polarity": pol,
                    "requires_memory": True,
                    "expected_interaction_mode": mode,
                    "complexity_tier": "large_model",
                    "primitive": e4_dim["positive_primitive"] if pol == "positive" else e4_dim["negative_primitive"],
                    "simulator_persona": SIMULATOR_STRESS_PERSONAS[0],
                    "is_e4_heldout": True,
                    "e4_stage_pair": ["Stage1_Freeze", "StageA_End"],
                })

    summary = summarize_allocation(assigned_personas, tasks_by_user)
    logger.info(
        "Allocated %d tasks across %d personas (splits=%s, mem=%.1f%%, pos=%.1f%%, comp=%.1f%%)",
        summary["total_tasks"],
        len(assigned_personas),
        summary["split_user_counts"],
        summary["actual_ratios"]["requires_memory_ratio"] * 100,
        summary["actual_ratios"]["positive_ratio"] * 100,
        summary["actual_ratios"]["composite_ratio"] * 100,
    )
    return assigned_personas, tasks_by_user, summary


def summarize_allocation(
    personas: list[dict[str, Any]],
    tasks_by_user: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Compute allocation statistics across dimensions, splits, ratios, and complexity tiers."""
    all_tasks = [t for ts in tasks_by_user.values() for t in ts]
    total = max(len(all_tasks), 1)
    split_users: dict[str, int] = {}
    for p in personas:
        split_users[p["partition"]] = split_users.get(p["partition"], 0) + 1

    dim_primary: dict[str, dict[str, int]] = {}
    dim_all: dict[str, int] = {}
    modes: dict[str, int] = {}
    tiers_by_split: dict[str, dict[str, int]] = {}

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

    return {
        "total_users": len(personas),
        "total_tasks": len(all_tasks),
        "split_user_counts": split_users,
        "e4_user_count": sum(1 for p in personas if p.get("e4_enabled")),
        "actual_ratios": {
            "requires_memory_ratio": round(sum(1 for t in all_tasks if t["requires_memory"]) / total, 4),
            "positive_ratio": round(sum(1 for t in all_tasks if t["polarity"] == "positive") / total, 4),
            "composite_ratio": round(sum(1 for t in all_tasks if t["is_composite"]) / total, 4),
        },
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
    """Create one targeted refill task to close a post-QC dimension coverage gap."""
    rng = random.Random(int(hashlib.sha256(f"{seed}:{persona['persona_id']}:{dim['code']}:{seq_num}".encode()).hexdigest()[:8], 16))
    req_mem = bool(dim.get("default_requires_memory", True))
    key = "interaction_modes_pos" if polarity == "positive" else "interaction_modes_neg"
    mode = rng.choice(dim.get(key) or ["I1.3"])
    tier = compute_complexity_tier(dim, polarity, [], mode, req_mem)
    sim = rng.choice(SIMULATOR_STRESS_PERSONAS) if mode.startswith(("I2.", "I3.")) else SIMULATOR_STRESS_PERSONAS[0]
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
        "primitive": dim["positive_primitive"] if polarity == "positive" else dim["negative_primitive"],
        "simulator_persona": sim,
        "is_e4_heldout": dim["code"] == "E4",
        "e4_stage_pair": ["Stage1_Freeze", "StageA_End"] if dim["code"] == "E4" else None,
        "is_refill": True,
    }
