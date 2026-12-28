"""按归档组合重新实例化故事线。只读取旧版规划、任务维度及分区，不重用原对话和答案。"""

from __future__ import annotations
import random, copy
from pathlib import Path
from collections import Counter
from src.pipeline.config import load_config
from src.pipeline.intent_constraints import lookup_material
from src.pipeline.rule_engine import BusinessRuleEngine
from src.pipeline.storyline_engine import build_user_storyline_and_specs
from src.pipeline.rolling_adapter import _add_labels, _intent_only, load_full_persona_pool
from scripts.migrate_review_batches import RUNS as ARCHIVE, SPLITS, rows, load, dump
from src.assessment_plan.evidence_paths import canonical

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".cache" / "bench_rebuild_v2"
SEED = 20261229


def take(data, keys):
    return {k: data[k] for k in keys.split() if k in data}


def extract(indices=range(1, 8), archive=ARCHIVE):
    plans = []
    for i in indices:
        path = next(archive.glob(f"batch_{i:02d}_*"))
        old = {u["persona_id"]: u for u in load(path / "user_plans.json")}
        for split in SPLITS:
            for s in rows(path / f"eval_ground_truth/{split}.jsonl"):
                uid = s["persona_id"]
                fresh = f"N{i:02d}_{uid}"
                card = take(
                    s["sample_factor_card"],
                    "primary_app primary_sub_service activity_tier time_span_days density topology ttl_days noise_band target_stage_a_events stage_a_semi_structured_ratio frequency_bands activity_frequency_profile e4_enabled input_modality required_modules",
                )
                card["time_span_days"] = s["sample_factor_card"].get(
                    "planned_time_span_days", card["time_span_days"]
                )
                prof = take(
                    s["profile"],
                    "dominant_apps activity_tier package_tier package_cn mos_target mos_baseline allow_low_latency_boost allow_uplink_boost",
                )
                planned = {t["task_id"]: t for t in old[uid]["planned_tasks"]}
                tasks = []
                for c in s["stage_b_eval_cases"]:
                    key = c["case_id"]
                    t = take(
                        planned.get(key, {}),
                        "subtype_id subtype_cn simulator_persona typo_variant_enabled include_optional_kqi resource_type",
                    )
                    t.update(
                        take(
                            c,
                            "primary_tag secondary_tags subtype_id subtype_cn polarity requires_memory complexity_tier expected_interaction_mode primitive input_modality is_composite checkpoint_anchor is_e4_heldout e4_stage_pair frequency_band",
                        )
                    )
                    sim = c["user_simulator_spec"]
                    t.setdefault(
                        "simulator_persona",
                        dict(
                            id=sim["simulator_persona"],
                            label=sim["simulator_persona_cn"],
                            behavior=sim["persona_behavior"],
                        ),
                    )
                    t.setdefault(
                        "include_optional_kqi", "with_optional_kqi" in c.get("expression_tags", [])
                    )
                    t.setdefault(
                        "typo_variant_enabled", "typo_variant" in c.get("expression_tags", [])
                    )
                    t.update(task_id=key.replace(uid, fresh, 1), persona_id=fresh, partition=split)
                    slots = (c.get("probe_spec") or {}).get("explicit_slots") or {}
                    if slots.get("material_id") and slots.get("ood_domain"):
                        t["scene_material_id"] = slots["material_id"]
                    tasks.append(t)
                plan = dict(
                    source=path.name,
                    source_id=uid,
                    persona_id=fresh,
                    partition=split,
                    card=card,
                    profile=prof,
                    has_history=bool(s["stage_a_events"]),
                    tasks=tasks,
                    e4_enabled=s["e4_enabled"],
                    **take(
                        s,
                        "factor_paths business_bindings fingerprint interaction_mode route_action storyline_track is_placeholder",
                    ),
                )
                plans.append(plan)
    return plans


def prepare(plans=None, work=WORK):
    cfg = load_config()
    cfg["seed"] = SEED
    rules = BusinessRuleEngine(cfg["business_rules"])
    pool = load_full_persona_pool(42)
    if plans is None:
        plans = extract()
    from scripts.service_usage import schedule_history, initial_usage
    used = Counter()
    records = []
    for plan in plans:
        uid = plan["persona_id"]
        usage = initial_usage(uid, plan["has_history"])
        req = plan["profile"]
        apps = req["dominant_apps"]
        tier = req["activity_tier"]
        pkg = req["package_tier"]
        rng = random.Random(str(SEED) + uid)
        eligible = [x for x in pool if x["activity_tier"] == tier and x["package_tier"] == pkg]
        eligible = eligible or [x for x in pool if x["activity_tier"] == tier]

        def score(x):
            return (
                apps[0] in x["dominant_apps"],
                len(set(x["dominant_apps"]) & set(apps)),
                -used[x["source_seed_id"]],
                rng.random(),
            )

        prof = copy.deepcopy(max(eligible, key=score))
        used[prof["source_seed_id"]] += 1
        orig = prof["dominant_apps"]
        prof["seed_package"] = prof["package_tier"]
        prof.update(req)
        card = copy.deepcopy(plan["card"])
        prof.update(
            persona_id=uid,
            partition=plan["partition"],
            e4_enabled=plan["e4_enabled"],
            sample_factor_card=card,
            noise_band=card["noise_band"],
            dominant_apps=apps,
            original_apps=orig,
        )
        for app in apps:
            if app not in prof["private_aliases"]:
                labels = [x["private_aliases"][app] for x in pool if x["private_aliases"].get(app)]
                prof["private_aliases"][app] = (
                    rng.choice(labels) if labels else rules.apps[app]["cn"] + "那边"
                )
        tasks = copy.deepcopy(plan["tasks"])
        card["service_usage_plan"] = {}
        if plan["has_history"]:
            from src.pipeline.procedural_pool import load_procedural_experiences

            catalog = {e["exp_id"]: e for e in load_procedural_experiences()}
            exps = {}
            for task in tasks:
                sub = task.get("subtype_id") or ""
                if "_EXP_" in sub:
                    key = "EXP_" + sub.split("_EXP_", 1)[1]
                elif (
                    task["primitive"]
                    in ("f3_procedural_clarify_and_route", "e4_stage_gain_generalize")
                    and task["expected_interaction_mode"] == "I2.6"
                ):
                    key = "EXP_CROWDED_VENUE_STABILITY"
                elif task["primitive"].startswith("f3_") or task["primitive"].startswith("e4_"):
                    from src.pipeline.procedural_pool import select_procedural_experience

                    key = select_procedural_experience(uid)["exp_id"]
                else:
                    continue
                exps[key] = catalog[key]
                task["planned_experience"] = key
            sizing = build_user_storyline_and_specs(copy.deepcopy(prof), copy.deepcopy(tasks), cfg, rules, planned_experiences=exps)
            schedule_history(usage, sizing["stage_a_events"], uid)
            card["service_usage_plan"] = usage
            row = build_user_storyline_and_specs(prof, tasks, cfg, rules, planned_experiences=exps)
        else:
            schedule_history(usage, [], uid)
            card["service_usage_plan"] = usage
            row = _intent_only(prof, tasks, rules, rng, None)
        row["sample_factor_card"]["service_usage_plan"] = usage
        plan["service_usage_plan"] = usage
        row["partition"] = plan["partition"]
        row["planned_tasks"] = tasks
        row["factor_paths"] = sorted(canonical(plan.get("factor_paths", [])))
        row["business_bindings"] = plan.get("business_bindings", [])
        row["origin"] = plan["source"]
        restore_materials(row["stage_b_eval_cases"], tasks)
        _add_labels(row, rules)
        records.append(row)
    dump(work / "plans.json", plans)
    dump(work / "skeleton.jsonl", records, True)
    return records


def restore_materials(cases, tasks):
    """Rehydrate scenario constraints by case ID, never by request position."""
    pending = {t["task_id"]:t["scene_material_id"] for t in tasks if t.get("scene_material_id")}
    for case in cases:
        mid = pending.pop(case["case_id"], None)
        if mid:
            slots = case["probe_spec"]["explicit_slots"]
            slots.pop("cross_scene_sub_intent", None)
            slots.update(lookup_material(mid))
    if pending:
        raise ValueError(f"未绑定场景素材的任务 {list(pending)}")
