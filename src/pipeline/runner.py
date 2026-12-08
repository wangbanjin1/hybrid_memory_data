"""End-to-end pipeline orchestrator with post-QC targeted gap refill and dashboard generation."""

from __future__ import annotations

import logging
import random
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.config import load_config, resolve_repo_path
from src.pipeline.dashboard_builder import build_and_write_dashboards
from src.pipeline.exporter import export_run_artifacts
from src.pipeline.llm_client import DashScopeClient
from src.pipeline.llm_generator import realize_samples_with_llm
from src.pipeline.qa_workbench_builder import build_and_write_qa_workbench
from src.pipeline.qc_gate import (
    compute_three_granularity_stats,
    run_heterogeneous_llm_audit,
    validate_sample_deterministic,
    verify_exported_dual_view_isolation,
)
from src.pipeline.registry_sync import load_effective_registry
from src.pipeline.rule_engine import BusinessRuleEngine
from src.pipeline.seed_enricher import enrich_personas
from src.pipeline.seed_loader import load_and_clean_seeds
from src.pipeline.storyline_engine import (
    _build_probe_spec,
    build_user_storyline_and_specs,
    fill_dry_run_surface,
)
from src.pipeline.task_allocator import allocate_tasks_for_dataset, make_refill_task

logger = logging.getLogger(__name__)


def _filter_failed_cases(samples: list[dict[str, Any]], per_sample_qc: list[dict[str, Any]]) -> int:
    """Drop Stage B cases that failed deterministic QC and log exact causes for traceability."""
    removed = 0
    qc_by_uid = {r["persona_id"]: r for r in per_sample_qc}
    for s in samples:
        uid = s["persona_id"]
        rec = qc_by_uid.get(uid) or {}
        bad_ids = set(rec.get("failed_case_ids") or [])
        if bad_ids:
            for cid in sorted(bad_ids):
                cid_errs = [e for e in (rec.get("errors") or []) if cid in e]
                logger.warning("Dropping failed QC case %s (%s): %s", cid, uid, cid_errs or "unknown")
            before = len(s["stage_b_eval_cases"])
            s["stage_b_eval_cases"] = [c for c in s["stage_b_eval_cases"] if c["case_id"] not in bad_ids]
            removed += before - len(s["stage_b_eval_cases"])
    return removed


def _append_refill_cases_for_gaps(
    samples: list[dict[str, Any]],
    gaps: list[dict[str, Any]],
    registry: dict[str, Any],
    cfg: dict[str, Any],
    rule_engine: BusinessRuleEngine,
    round_idx: int,
) -> list[dict[str, Any]]:
    """Generate targeted replacement Stage B probe specs solely for uncovered dimension gaps."""
    dim_by_code = {d["code"]: d for d in registry["minimal_dimensions"]}
    added_samples: list[dict[str, Any]] = []
    for g_idx, gap in enumerate(gaps):
        dim = dim_by_code.get(gap["code"])
        if not dim:
            continue
        # Pick eligible persona (prefer E4-enabled if gap is E4)
        pool = [s for s in samples if (gap["code"] != "E4" or s.get("e4_enabled"))] or samples
        target = pool[(round_idx * 7 + g_idx) % len(pool)]
        refill_task = make_refill_task(
            target["profile"], dim, gap["polarity"], seq_num=round_idx * 100 + g_idx + 1, seed=int(cfg["seed"])
        )
        # Reconstruct lightweight context from target sample
        p = target["profile"]
        apps = p["dominant_apps"]
        primary_app = apps[0]
        p_sub = rule_engine.apps[primary_app]["sub_services"][0]
        sec_app = apps[1] if len(apps) > 1 else "dingtalk_meeting"
        s_sub = rule_engine.apps[sec_app]["sub_services"][0]
        weak_app = apps[2] if len(apps) > 2 else "weixin_voip"
        w_sub = rule_engine.apps[weak_app]["sub_services"][0]
        unseen = next((a for a in rule_engine.apps if a not in set(apps) and a != "douyin_live"), "tencent_start_cloudgame")
        smooth_tickets = [e for e in target["stage_a_events"] if e["carrier"] == "ticket" and e["run_status"] == "smooth"]
        smooth_ref = smooth_tickets[0] if smooth_tickets else target["stage_a_events"][0]
        same_day_alt = smooth_tickets[1] if len(smooth_tickets) > 1 else smooth_ref
        stall_ref = next((e for e in target["stage_a_events"] if e.get("passive_degradation")), smooth_ref)
        alias_node = next((e for e in target["stage_a_events"] if e["role"] == "alias_dialogue"), smooth_ref)
        branch_node = next((e for e in target["stage_a_events"] if e["role"] == "branch_start"), smooth_ref)
        clarify_node = next((e for e in target["stage_a_events"] if e["role"] == "clarify_learn"), smooth_ref)
        consult_node = next((e for e in target["stage_a_events"] if e["role"] == "hypothetical_consult"), smooth_ref)
        ctx = {
            "primary_app": primary_app,
            "primary_sub": p_sub,
            "primary_kqi": smooth_ref["kpi"],
            "primary_alias": p["private_aliases"].get(primary_app, rule_engine.apps[primary_app]["cn"]),
            "primary_occurrence_count": 4,
            "primary_node_ids": [smooth_ref["node_id"]],
            "alias_node_id": alias_node["node_id"],
            "branch_app": sec_app,
            "branch_sub": s_sub,
            "branch_kqi": rule_engine.apps[sec_app]["default_kqi"],
            "branch_start_node_id": branch_node["node_id"],
            "branch_occurrence_count": 3,
            "during_ttl_dt": None,
            "consult_app": consult_node.get("app") or sec_app,
            "consult_sub": consult_node.get("sub_service") or s_sub,
            "consult_node_id": consult_node["node_id"],
            "weak_app": weak_app,
            "weak_sub": w_sub,
            "weak_kqi": rule_engine.apps[weak_app]["default_kqi"],
            "weak_occurrence_count": 1,
            "weak_node_ids": [smooth_ref["node_id"]],
            "clarify_node_id": clarify_node["node_id"],
            "mig_old_app": "youku_vod",
            "mig_old_node_ids": [],
            "mig_new_app": "bilibili_vod",
            "mig_new_sub": "视频点播",
            "mig_new_kqi": rule_engine.apps["bilibili_vod"]["default_kqi"],
            "mig_new_node_ids": [],
            "unseen_app": unseen,
            "unseen_sub": rule_engine.apps[unseen]["sub_services"][0],
            "v_main": next(iter(p["location_mapping_hidden"].values())),
            "v_branch": list(p["location_mapping_hidden"].values())[1 % len(p["location_mapping_hidden"])],
            "v_edge": list(p["location_mapping_hidden"].values())[-1],
            "v_ent": list(p["location_mapping_hidden"].values())[-1],
            "v_home_indoor": "家里客厅",
            "smooth_ref_node": smooth_ref,
            "latest_smooth_before_stall": smooth_ref,
            "first_smooth_seed_node": smooth_ref,
            "chitchat_node": None,
            "sub_app_pair": None,
            "branch_tickets": [],
            "same_day_pair": (smooth_ref, same_day_alt),
            "stall_ref_node": stall_ref,
            "noise_node_ids": [],
            "peak_h": p["active_hours"][0] if p["active_hours"] else 15,
            "last_stage_a_dt": datetime.strptime(target["stage_a_events"][-1]["timestamp"], "%Y-%m-%d %H:%M:%S"),
        }
        rng = random.Random(int(cfg["seed"]) + round_idx * 1000 + g_idx)
        new_case = _build_probe_spec(p, refill_task, len(target["stage_b_eval_cases"]) + g_idx, ctx, rule_engine, rng)
        new_case["is_refill"] = True
        target["stage_b_eval_cases"].append(new_case)
        added_samples.append({"profile": p, "stage_a_events": [], "stage_b_eval_cases": [new_case]})
    return added_samples


def run_pipeline(
    preset_path: str | Path | None = None,
    cli_overrides: list[str] | None = None,
    dry_run: bool = False,
    run_id: str | None = None,
    force_sync: bool = False,
) -> dict[str, Any]:
    """Execute full configurable pipeline end-to-end and return summary + artifact paths."""
    cfg = load_config(preset_path=preset_path, cli_overrides=cli_overrides)
    if dry_run:
        cfg["llm"]["enabled"] = False

    effective_run_id = run_id or datetime.now().strftime("run_%Y%m%d_%H%M%S")
    cache_dir = resolve_repo_path(cfg["paths"]["cache_dir"])
    runs_dir = resolve_repo_path(cfg["paths"]["runs_dir"])
    run_dir = runs_dir / effective_run_id
    dashboard_root = resolve_repo_path(cfg["paths"]["dashboard_root"])

    # Step 0: Sync Excel dimension tables + merge local overrides
    registry = load_effective_registry(cfg, force_sync=force_sync)
    rule_engine = BusinessRuleEngine(cfg["business_rules"])

    # Optional real LLM client
    client = DashScopeClient(cfg["llm"], cache_dir) if cfg["llm"]["enabled"] else None

    # Step 1-2: Load, clean, and enrich real user seeds
    raw_path = resolve_repo_path(cfg["paths"]["raw_profiles"])
    seeds = load_and_clean_seeds(raw_path, max_users=int(cfg["dataset"]["max_users"]))
    personas = enrich_personas(seeds, cfg, cache_dir, llm_client=client)

    # Step 3: Reverse-allocate tasks matching all configured ratios & splits
    assigned_personas, tasks_by_user, alloc_summary = allocate_tasks_for_dataset(personas, cfg, registry)
    user_plans = [
        {
            "persona_id": p["persona_id"],
            "source_seed_id": p["source_seed_id"],
            "partition": p["partition"],
            "archetype": p["archetype"],
            "package_tier": p["package_tier"],
            "package_cn": p["package_cn"],
            "activity_tier": p["activity_tier"],
            "e4_enabled": p.get("e4_enabled", False),
            "dominant_apps": p.get("dominant_apps") or [],
            "location_mapping_hidden": p.get("location_mapping_hidden") or {},
            "sample_factor_card": p.get("sample_factor_card") or {},
            "planned_tasks": [
                {
                    "task_id": t["task_id"],
                    "primary_tag": t["primary_tag"],
                    "secondary_tags": t.get("secondary_tags") or [],
                    "polarity": t["polarity"],
                    "subtype_id": t.get("subtype_id", ""),
                    "subtype_cn": t.get("subtype_cn", ""),
                    "primitive": t["primitive"],
                    "expected_interaction_mode": t["expected_interaction_mode"],
                    "input_modality": t["input_modality"],
                    "simulator_persona": t.get("simulator_persona"),
                    "checkpoint_anchor": t["checkpoint_anchor"],
                    "frequency_band": t["frequency_band"],
                    "time_expr_style": t.get("time_expr_style"),
                    "speech_act_style": t.get("speech_act_style"),
                    "kqi_expr_style": t.get("kqi_expr_style"),
                    "assigned_habit_phrase": t.get("assigned_habit_phrase"),
                    "prefer_personalized_alias": bool(t.get("prefer_personalized_alias")),
                    "typo_variant_enabled": bool(t.get("typo_variant_enabled")),
                    "include_optional_kqi": bool(t.get("include_optional_kqi")),
                }
                for t in tasks_by_user[p["persona_id"]]
            ],
        }
        for p in assigned_personas
    ]

    # Step 4: Deterministic Stage A storylines, state machine checkpoints & Stage B probe specs
    samples = [
        build_user_storyline_and_specs(p, tasks_by_user[p["persona_id"]], cfg, rule_engine)
        for p in assigned_personas
    ]

    # Step 5: Surface realization (direct LLM creation + >0.88 dedup OR explicit --dry-run)
    gen_telemetry: dict[str, Any] = {}
    if client is not None:
        gen_telemetry = realize_samples_with_llm(samples, cfg, client, registry)
    else:
        samples = [fill_dry_run_surface(s) for s in samples]

    # Step 6: Two-stage QC + targeted gap refill loop
    refill_log: list[dict[str, Any]] = []
    max_refills = int(cfg["qc"].get("max_refill_rounds", 2))
    for r_idx in range(max_refills + 1):
        per_sample_qc = [validate_sample_deterministic(s, cfg, rule_engine) for s in samples]
        three_gran = compute_three_granularity_stats(samples, registry, cfg)
        gaps = three_gran["granularity_1_dimensions"]["gaps"]
        any_failed = any(not r["passed"] for r in per_sample_qc)
        if not gaps and not any_failed:
            break
        if r_idx == max_refills:
            break
        dropped = _filter_failed_cases(samples, per_sample_qc)
        three_gran_after = compute_three_granularity_stats(samples, registry, cfg)
        gaps_after = three_gran_after["granularity_1_dimensions"]["gaps"]
        if gaps_after:
            refill_wrappers = _append_refill_cases_for_gaps(
                samples, gaps_after, registry, cfg, rule_engine, round_idx=r_idx + 1
            )
            if client is not None:
                realize_samples_with_llm(refill_wrappers, cfg, client, registry)
            else:
                for w in refill_wrappers:
                    filled = fill_dry_run_surface(w)
                    w["stage_b_eval_cases"][0].update(filled["stage_b_eval_cases"][0])
        refill_log.append({"round": r_idx + 1, "dropped_failed_cases": dropped, "refilled_gaps": len(gaps_after)})

    per_sample_qc = [validate_sample_deterministic(s, cfg, rule_engine) for s in samples]
    three_gran = compute_three_granularity_stats(samples, registry, cfg)
    llm_audit = run_heterogeneous_llm_audit(samples, cfg, client)

    total_det_errors = sum(r["error_count"] for r in per_sample_qc)
    qc_report: dict[str, Any] = {
        "schema_version": cfg.get("schema_version", "3.1"),
        "all_passed": total_det_errors == 0 and three_gran["granularity_3_storylines"]["split_zero_overlap"],
        "total_deterministic_errors": total_det_errors,
        "refill_log": refill_log,
        "allocation_summary": alloc_summary,
        "three_granularity": three_gran,
        "llm_semantic_audit": llm_audit,
        "per_sample": per_sample_qc,
        "reload_isolation_errors": [],
    }

    llm_telemetry = {
        "generation": gen_telemetry,
        "api_usage": client.usage if client is not None else {},
    }

    # Step 7: Atomic dual-view export + reload dual-view isolation verification + dashboard + QA workbench
    run_summary = export_run_artifacts(
        run_dir, effective_run_id, samples, cfg, registry, rule_engine, qc_report, llm_telemetry, user_plans=user_plans
    )
    reload_errors = verify_exported_dual_view_isolation(run_dir)
    if reload_errors:
        qc_report["reload_isolation_errors"] = reload_errors
        qc_report["all_passed"] = False
        run_summary["reload_isolation_errors"] = len(reload_errors)
        run_summary["all_passed"] = False
        export_run_artifacts(
            run_dir, effective_run_id, samples, cfg, registry, rule_engine, qc_report, llm_telemetry, user_plans=user_plans
        )

    dash_path, index_path = build_and_write_dashboards(
        dashboard_root, effective_run_id, samples, cfg, registry, qc_report, run_summary
    )
    workbench_path = build_and_write_qa_workbench(
        dashboard_root, effective_run_id, samples, cfg, registry, qc_report, run_summary, user_plans
    )
    logger.info(
        "Run %s finished: all_passed=%s, users=%d, sessions=%d, gaps=%d, det_errors=%d, dashboard=%s, workbench=%s",
        effective_run_id,
        run_summary["all_passed"],
        run_summary["total_users"],
        run_summary["total_sessions"],
        run_summary["dimension_gap_count"],
        run_summary["deterministic_errors"],
        dash_path,
        workbench_path,
    )
    return {
        "run_id": effective_run_id,
        "run_dir": str(run_dir),
        "dashboard_path": str(dash_path),
        "workbench_path": str(workbench_path),
        "index_path": str(index_path),
        "summary": run_summary,
    }
