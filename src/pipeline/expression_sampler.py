"""Two-level quota + under-sampled-first deterministic sampler for the 5-slot intent expression spec.

Nesting order:
  1. Outer layer (A-E 216 valid combinations): allocates sample quotas by normalized probability with long-tail floor = 1.
  2. Middle layer (Slot ② 诉求主干 + Slot ③ 信息完整与呈现): picks capacity-deciding factors via under-sampled-first rotation.
  3. Inner layer (Slot ① 话语铺垫 + Slot ④ 句式与语气 + Slot ⑤ 节奏噪声): applies expression wrappers by configured ratio.
"""

from __future__ import annotations

import logging
import random
import re
from typing import Any

logger = logging.getLogger(__name__)

_RANGE_RE = re.compile(r"([PB]\d)_(\d{3})\s*[–\-~]\s*([PB]\d)_(\d{3})")
_SINGLE_RE = re.compile(r"\b([PB]\d_\d{3})\b")


def expand_stable_id_refs(text: str) -> list[str]:
    """Expand stable ID ranges (e.g., 'P2_001–P2_005,P2_037') into ordered unique IDs."""
    ids: list[str] = []
    seen: set[str] = set()
    for p1, n1, p2, n2 in _RANGE_RE.findall(text):
        if p1 != p2:
            continue
        start, end = int(n1), int(n2)
        if start <= end and (end - start) <= 200:
            for k in range(start, end + 1):
                fid = f"{p1}_{k:03d}"
                if fid not in seen:
                    ids.append(fid)
                    seen.add(fid)
    for fid in _SINGLE_RE.findall(text):
        if fid not in seen:
            ids.append(fid)
            seen.add(fid)
    return ids


def parse_combo_slot_pools(
    combo: dict[str, Any],
    active_ids_by_prefix: dict[str, list[str]],
) -> dict[str, list[str]]:
    """Extract allowed stable factor IDs per prefix (P1..P5) from a combination's constraint summary."""
    constraint = str(combo.get("slot_constraint") or "")
    ks = combo.get("keys") or {}
    is_3gpp = ks.get("A") == "A2"
    is_first_use = ks.get("B") == "B1"

    # Separate banned prefixes mentioned after "禁" from allowed references
    banned: set[str] = set()
    for seg in re.split(r"[；;]", constraint):
        if "禁" in seg:
            for m_part in seg.split("禁")[1:]:
                banned.update(expand_stable_id_refs(m_part))

    mentioned = expand_stable_id_refs(constraint)
    pools: dict[str, list[str]] = {p: [] for p in ("P1", "P2", "P3", "P4", "P5")}
    for fid in mentioned:
        prefix = fid.split("_")[0]
        if prefix in pools and fid not in banned and fid in active_ids_by_prefix.get(prefix, []):
            pools[prefix].append(fid)

    # Fallback for slots that allow rotation without explicit IDs listed
    if not pools["P2"]:
        pools["P2"] = [x for x in active_ids_by_prefix.get("P2", []) if x not in banned]
    if not pools["P3"]:
        pools["P3"] = [x for x in active_ids_by_prefix.get("P3", []) if x not in banned]
    if is_3gpp:
        pools["P1"], pools["P4"], pools["P5"] = [], [], []
    else:
        if not pools["P4"]:
            pools["P4"] = [x for x in active_ids_by_prefix.get("P4", []) if x not in banned]
        if is_first_use:
            pools["P3"] = [x for x in pools["P3"] if x not in banned]
            pools["P5"] = [x for x in pools["P5"] if x not in banned]
    return pools


def _pick_least_used(pool: list[str], usage: dict[str, int], rng: random.Random) -> str | None:
    if not pool:
        return None
    min_cnt = min(usage.get(fid, 0) for fid in pool)
    candidates = [fid for fid in pool if usage.get(fid, 0) == min_cnt]
    chosen = rng.choice(candidates)
    usage[chosen] = usage.get(chosen, 0) + 1
    return chosen


def sample_expression_plan(
    spec: dict[str, Any],
    *,
    total_samples: int | None = None,
    seed: int = 20261216,
    include_pending: bool = False,
    wrapper_style_rate: float = 0.50,
    noise_overlay_rate: float = 0.10,
) -> dict[str, Any]:
    """Generate a deterministic, quota-balanced expression sampling plan across 216 valid A-E combos."""
    rng = random.Random(seed)
    target_total = max(1, int(total_samples or spec.get("base_sample_total") or 1000))

    active_factors = [
        f for f in (spec.get("factors") or [])
        if include_pending or f.get("source_status") != "外部反哺待审核"
    ]
    factor_by_id = {f["id"]: f for f in active_factors}
    active_ids_by_prefix: dict[str, list[str]] = {p: [] for p in ("P1", "P2", "P3", "P4", "P5", "B0")}
    for f in active_factors:
        prefix = str(f["id"]).split("_")[0]
        if prefix in active_ids_by_prefix:
            active_ids_by_prefix[prefix].append(f["id"])

    valid_combos = [c for c in (spec.get("combinations") or []) if c.get("valid")]
    usage: dict[str, int] = {fid: 0 for fid in factor_by_id}
    cards: list[dict[str, Any]] = []

    for c in valid_combos:
        quota = max(1, int(round(float(c.get("final_prob", 0.0)) * target_total)))
        pools = parse_combo_slot_pools(c, active_ids_by_prefix)
        ks = c["keys"]
        is_3gpp = ks.get("A") == "A2"

        for idx_in_combo in range(quota):
            p2_id = _pick_least_used(pools["P2"], usage, rng)
            p3_id = _pick_least_used(pools["P3"], usage, rng)
            p1_id = None
            p4_ids: list[str] = []
            p5_ids: list[str] = []

            if not is_3gpp:
                if pools["P1"] and (ks.get("D") in ("D2", "D3") or rng.random() < 0.35):
                    p1_id = _pick_least_used(pools["P1"], usage, rng)
                if pools["P4"] and rng.random() < wrapper_style_rate:
                    first_p4 = _pick_least_used(pools["P4"], usage, rng)
                    if first_p4:
                        p4_ids.append(first_p4)
                if pools["P5"] and (ks.get("E") in ("E3", "E4") or rng.random() < noise_overlay_rate):
                    first_p5 = _pick_least_used(pools["P5"], usage, rng)
                    if first_p5:
                        p5_ids.append(first_p5)

            chosen_ids = [x for x in [p1_id, p2_id, p3_id, *p4_ids, *p5_ids] if x]
            cards.append({
                "card_id": f"EXPR_{len(cards) + 1:04d}",
                "combo_key": c["combo_key"],
                "tier": c.get("tier", ""),
                "combo_seq": idx_in_combo + 1,
                "slots": {
                    "P1": p1_id,
                    "P2": p2_id,
                    "P3": p3_id,
                    "P4": p4_ids,
                    "P5": p5_ids,
                },
                "factor_ids": chosen_ids,
                "factor_labels": [factor_by_id[fid]["label"] for fid in chosen_ids if fid in factor_by_id],
            })

    covered_ids = sorted(fid for fid, cnt in usage.items() if cnt > 0 and not fid.startswith("B0_"))
    total_expr_factors = sum(len(active_ids_by_prefix[p]) for p in ("P1", "P2", "P3", "P4", "P5"))
    logger.info(
        "Sampled %d expression cards across %d valid combos (covered %d/%d expression factors)",
        len(cards),
        len(valid_combos),
        len(covered_ids),
        total_expr_factors,
    )
    return {
        "target_total": target_total,
        "actual_total": len(cards),
        "valid_combos_covered": len(valid_combos),
        "expression_factors_covered": len(covered_ids),
        "expression_factors_total": total_expr_factors,
        "coverage_ratio": round(len(covered_ids) / total_expr_factors, 4) if total_expr_factors else 0.0,
        "cards": cards,
    }
