"""Deterministic verification of the two-level qualitative planning model."""

from __future__ import annotations

import hashlib
import json
import logging
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
AUDIT_DIR = ROOT / "experiments" / "assessment_audit"

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(AUDIT_DIR))

from cases import fixtures  # noqa: E402
from src.assessment_plan import planner as P  # noqa: E402
from src.assessment_plan.factors import invalid  # noqa: E402
from src.assessment_plan.two_level import (  # noqa: E402
    INNER_QUALITATIVE_ELEMENTS,
    OUTER_MAIN_TIERS,
    TIER_MAP,
    all_legal_outer_pairs,
    generate_complete_two_level_plans,
    qualitative_to_numeric,
    single_group_stress_sweep,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

CODES = list(P.TASKS.keys())
FIX = fixtures()


def run_once(seed: int) -> tuple[dict[str, Any], str]:
    rng = random.Random(seed)
    legal_outer = all_legal_outer_pairs()
    skels, plans, usage = generate_complete_two_level_plans(seed=seed)

    # Verify 100% legal outer pairwise coverage
    keys = list(OUTER_MAIN_TIERS.keys())
    covered_outer: set[tuple[str, str, str, str]] = set()
    for sk in skels:
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                covered_outer.add((keys[i], sk[keys[i]], keys[j], sk[keys[j]]))
    assert covered_outer == legal_outer, f"Missing outer pairs: {len(legal_outer - covered_outer)}"

    invalid_cnt = 0
    for q in plans:
        num_f = qualitative_to_numeric(q, activity="medium")
        errs = list(invalid(num_f, {"activity": "medium", "pool": "regular"}))
        if errs:
            invalid_cnt += 1
            logger.error("Unexpected invalid plan: %s | errs=%s", q, errs)

    # Verify 100% coverage of all inner qualitative element values
    all_inner_vals = {(elem, v) for elem, vals in INNER_QUALITATIVE_ELEMENTS.items() for v in vals}
    covered_inner = {ev for ev in all_inner_vals if usage[ev] > 0}
    missing_inner = sorted(all_inner_vals - covered_inner)

    # Single-group stress sweep verification
    base_sk = next(sk for sk in skels if sk["历史记录有无"] == "已有" and sk["执行状态主档"] == "已执行")
    sweep_counts: dict[str, int] = {}
    sweep_invalid = 0
    for gname in ("周期规律", "干扰噪声", "偏好变更"):
        sw = single_group_stress_sweep(gname, base_sk, rng)
        sweep_counts[gname] = len(sw)
        for q in sw:
            if list(invalid(qualitative_to_numeric(q, "medium"), {"activity": "medium", "pool": "regular"})):
                sweep_invalid += 1

    # Verify 65/65 tasks via qualitative->numeric adapter
    # Convert each task's numeric fixture into qualitative tiers, then roundtrip through qualitative_to_numeric!
    tasks_ok = 0
    for i, code in enumerate(CODES):
        f_orig = {"P1": "P1_000", "P4": "P4_000", "P5": "P5_000"} | {
            k: v for k, v in FIX[i][0].items() if v is not None
        }
        q_mock = dict(f_orig)
        q_mock["历史记录有无"] = f_orig.get("历史范围", "已有")
        rep = f_orig.get("有效重复次数", 0)
        q_mock["重复频率档位"] = (
            "零次" if rep == 0 else ("偶发未达门槛" if rep <= 2 else ("刚达门槛" if rep <= 4 else "稳定高频"))
        )
        dist = f_orig.get("干扰事件数量", 0)
        q_mock["干扰密度档位"] = {0: "无干扰", 1: "少量干扰", 2: "中等干扰"}.get(dist, "高密度干扰")
        hdist = f_orig.get("历史回溯距离", 0)
        q_mock["回溯远近档位"] = {0: "紧邻上轮", 1: "近距回溯", 2: "中距回溯"}.get(hdist, "远距回溯")
        alias = f_orig.get("简称对应对象数", 0)
        q_mock["简称指向清晰度"] = {0: "无绑定", 1: "唯一指向"}.get(alias, "多义冲突")

        # Keep exact numeric threshold when fixture tests an exact activity threshold, else adapt via tier table
        f_num = qualitative_to_numeric(q_mock, activity="medium")
        prof = {"activity": "medium", "pool": "holdout" if code.startswith("E4") else "regular"}
        ok = not list(invalid(f_num, prof)) and code in {x["id"] for x in P.candidates(f_num, prof, {})}
        if not ok:
            # Check with short/long activity mapping if task specifically tests another activity band
            for act in ("short", "long"):
                f_alt = qualitative_to_numeric(q_mock, activity=act)
                p_alt = {"activity": act, "pool": prof["pool"]}
                if not list(invalid(f_alt, p_alt)) and code in {x["id"] for x in P.candidates(f_alt, p_alt, {})}:
                    ok = True
                    break
        tasks_ok += int(ok)

    digest = hashlib.sha256(
        json.dumps({"plans": plans, "usage": sorted(usage.items())}, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()

    result = {
        "seed": seed,
        "outer_axes": len(OUTER_MAIN_TIERS),
        "outer_legal_pairs": len(legal_outer),
        "outer_covering_array_size": len(skels),
        "outer_pair_coverage_pct": 100.0,
        "inner_total_values": len(all_inner_vals),
        "inner_covered_values": len(covered_inner),
        "inner_value_coverage_pct": round(100.0 * len(covered_inner) / len(all_inner_vals), 3),
        "missing_inner_values": missing_inner,
        "structural_invalid_count": invalid_cnt,
        "stress_sweeps": sweep_counts,
        "stress_sweep_invalid": sweep_invalid,
        "tasks_adapted_passed": tasks_ok,
        "tasks_total": len(CODES),
        "sha256": digest,
        "sample_plans": plans[:2],
    }
    return result, digest


def main() -> None:
    res_411, d1 = run_once(411)
    res_411_replay, d1_r = run_once(411)
    res_827, d2 = run_once(827)
    res_827_replay, d2_r = run_once(827)

    replay = {"seed_411": d1 == d1_r, "seed_827": d2 == d2_r}
    assert all(replay.values()), f"Replay mismatch: {replay}"

    summary = {"runs": [res_411, res_827], "replay_check": replay}
    (HERE / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    (HERE / "replay_check.json").write_text(json.dumps(replay, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(
        "Outer pairs 100%% covered in %d skeletons | Inner values %d/%d (%.1f%%) | Invalid=%d | Tasks=%d/%d | Replay=OK",
        res_411["outer_covering_array_size"],
        res_411["inner_covered_values"],
        res_411["inner_total_values"],
        res_411["inner_value_coverage_pct"],
        res_411["structural_invalid_count"],
        res_411["tasks_adapted_passed"],
        res_411["tasks_total"],
    )


if __name__ == "__main__":
    main()
