"""Blueprint-First Three-Layer Memory constructor & time-interval snapshot slicer (V4).

Architecture:
1. Construct the user's Three-Layer Memory Blueprint upfront with explicit `[t_valid, t_invalid)`
   lifecycles aligned to Sub-table 3 (`2.1-2.4` semantic, `3.1-3.3` procedural, `1.1` episodic).
2. Reverse-materialize Stage A physical carriers (structured tickets, natural-language dialogues,
   and 3GPP Option-1 semi-structured drafts) from the blueprint.
3. Slice semantic & procedural snapshots directly by `[t_valid, t_invalid)` at any checkpoint
   timestamp, aggregate realized valid events into `episodic_memory`, and attach `evidence_ids`.
"""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any

from src.pipeline.memory_state_machine import (
    DEFAULT_FREQUENCY_BANDS,
    NOISE_ROLES,
    classify_frequency_band,
)


def _ts_le(a: str | None, b: str) -> bool:
    return bool(a) and str(a) <= b


def _ts_gt(a: str | None, b: str) -> bool:
    return a is None or str(a) > b


def build_user_memory_blueprint(
    persona: dict[str, Any],
    plan_ctx: dict[str, Any],
    frequency_bands: dict[str, list[int]] | None = None,
) -> dict[str, Any]:
    """Construct the V4 Three-Layer Memory Blueprint upfront with `[t_valid, t_invalid)` lifecycles."""
    uid = persona["persona_id"]
    bands = frequency_bands or DEFAULT_FREQUENCY_BANDS

    primary_app = plan_ctx["primary_app"]
    primary_sub = plan_ctx["primary_sub"]
    primary_alias = plan_ctx["primary_alias"]
    primary_kqi_init = copy.deepcopy(plan_ctx["primary_kqi_initial"])
    primary_kqi_final = copy.deepcopy(plan_ctx["primary_kqi_final"])
    branch_app = plan_ctx["branch_app"]
    branch_sub = plan_ctx["branch_sub"]
    branch_kqi = copy.deepcopy(plan_ctx["branch_kqi"])
    weak_app = plan_ctx["weak_app"]
    weak_sub = plan_ctx["weak_sub"]
    mig_old_app = plan_ctx["mig_old_app"]
    mig_new_app = plan_ctx["mig_new_app"]
    mig_new_sub = plan_ctx["mig_new_sub"]
    mig_new_kqi = copy.deepcopy(plan_ctx["mig_new_kqi"])
    unseen_app = plan_ctx["unseen_app"]
    v_main = plan_ctx["v_main"]
    v_branch = plan_ctx["v_branch"]
    c_main = plan_ctx["c_main"]
    c_branch = plan_ctx["c_branch"]
    peak_h = int(plan_ctx["peak_h"])

    ts_main_start = plan_ctx["ts_main_start"]
    ts_alias = plan_ctx["ts_alias"]
    ts_conflict = plan_ctx["ts_conflict"]
    ts_branch_start = plan_ctx["ts_branch_start"]
    ts_branch_expire = plan_ctx["ts_branch_expire"]
    ts_clarify = plan_ctx["ts_clarify"]
    ts_overrule = plan_ctx["ts_overrule"]
    ts_mig_old_start = plan_ctx["ts_mig_old_start"]
    ts_mig_new_start = plan_ctx["ts_mig_new_start"]
    ts_mig_promoted = plan_ctx["ts_mig_promoted"]
    ttl_days = int(plan_ctx["ttl_days"])

    active_mods = set(plan_ctx.get("active_module_ids") or [
        "MOD_BASE_ROUTINE",
        "MOD_CONFLICT_RESOLVE",
        "MOD_TTL_BRANCH",
        "MOD_WEAK_FREQ",
        "MOD_IMPLICIT_MIGRATION",
        "MOD_PROCEDURAL_LEARN",
    ])
    mod_dims: dict[str, list[str]] = plan_ctx.get("module_dimensions_map") or {}

    # Sub-table 3: 2.1 Personalized Expressions (strictly grounded in realized Stage A dialogues)
    expressions = [
        {
            "expr_id": f"EXPR_ALIAS_{uid}",
            "subtype": "alias_1to1",
            "alias": primary_alias,
            "target_app": primary_app,
            "target_sub_service": primary_sub,
            "scope": f"场所_{v_main}",
            "t_valid": ts_alias,
            "t_invalid": None,
            "module_id": "MOD_BASE_ROUTINE",
            "driven_by_dimensions": mod_dims.get("MOD_BASE_ROUTINE", []),
            "evidence_ids": [],
        },
    ]

    # Sub-table 3: 2.2-2.3 Scoped Preferences built strictly from active dimension-driven modules
    scoped_preferences: list[dict[str, Any]] = []
    if "MOD_CONFLICT_RESOLVE" in active_mods and ts_conflict:
        scoped_preferences.append({
            "pref_id": f"PREF_MAIN_INIT_{uid}",
            "key": f"{primary_app}|{primary_sub}|场所_{v_main}",
            "app": primary_app,
            "sub_service": primary_sub,
            "scope": f"场所_{v_main}",
            "cell_id": c_main,
            "venue": v_main,
            "kpi": primary_kqi_init,
            "t_valid": ts_main_start,
            "t_invalid": ts_conflict,
            "superseded_reason": "explicit_dialogue_overrides_historical",
            "ttl_days": None,
            "expires_at": None,
            "source_channel": "dialogue_and_ticket",
            "module_id": "MOD_BASE_ROUTINE",
            "driven_by_dimensions": mod_dims.get("MOD_BASE_ROUTINE", []),
            "evidence_ids": [],
        })
        scoped_preferences.append({
            "pref_id": f"PREF_MAIN_FINAL_{uid}",
            "key": f"{primary_app}|{primary_sub}|场所_{v_main}",
            "app": primary_app,
            "sub_service": primary_sub,
            "scope": f"场所_{v_main}",
            "cell_id": c_main,
            "venue": v_main,
            "kpi": primary_kqi_final,
            "t_valid": ts_conflict,
            "t_invalid": None,
            "superseded_reason": None,
            "ttl_days": None,
            "expires_at": None,
            "source_channel": "corrections",
            "module_id": "MOD_CONFLICT_RESOLVE",
            "driven_by_dimensions": mod_dims.get("MOD_CONFLICT_RESOLVE", []),
            "evidence_ids": [],
        })
    else:
        scoped_preferences.append({
            "pref_id": f"PREF_MAIN_{uid}",
            "key": f"{primary_app}|{primary_sub}|场所_{v_main}",
            "app": primary_app,
            "sub_service": primary_sub,
            "scope": f"场所_{v_main}",
            "cell_id": c_main,
            "venue": v_main,
            "kpi": primary_kqi_final,
            "t_valid": ts_main_start,
            "t_invalid": None,
            "superseded_reason": None,
            "ttl_days": None,
            "expires_at": None,
            "source_channel": "dialogue_and_ticket",
            "module_id": "MOD_BASE_ROUTINE",
            "driven_by_dimensions": mod_dims.get("MOD_BASE_ROUTINE", []),
            "evidence_ids": [],
        })

    if "MOD_TTL_BRANCH" in active_mods and ts_branch_start:
        scoped_preferences.append({
            "pref_id": f"PREF_TTL_BRANCH_{uid}",
            "key": f"{branch_app}|{branch_sub}|临时外出_{v_branch}",
            "app": branch_app,
            "sub_service": branch_sub,
            "scope": f"临时外出_{v_branch}",
            "cell_id": c_branch,
            "venue": v_branch,
            "kpi": branch_kqi,
            "t_valid": ts_branch_start,
            "t_invalid": ts_branch_expire,
            "superseded_reason": "ttl_expired",
            "ttl_days": ttl_days,
            "expires_at": ts_branch_expire,
            "source_channel": "dialogue_explicit",
            "module_id": "MOD_TTL_BRANCH",
            "driven_by_dimensions": mod_dims.get("MOD_TTL_BRANCH", []),
            "evidence_ids": [],
        })

    if "MOD_IMPLICIT_MIGRATION" in active_mods and ts_mig_old_start and ts_mig_new_start:
        scoped_preferences.append({
            "pref_id": f"PREF_MIG_OLD_{uid}",
            "key": f"{mig_old_app}|视频点播|晚间固定娱乐",
            "app": mig_old_app,
            "sub_service": "视频点播",
            "scope": "晚间固定娱乐",
            "cell_id": None,
            "venue": None,
            "kpi": copy.deepcopy(plan_ctx["mig_old_kqi"]),
            "t_valid": ts_mig_old_start,
            "t_invalid": ts_mig_promoted,
            "superseded_reason": "data_driven_implicit_migration",
            "ttl_days": None,
            "expires_at": None,
            "source_channel": "ticket_accumulated",
            "module_id": "MOD_IMPLICIT_MIGRATION",
            "driven_by_dimensions": mod_dims.get("MOD_IMPLICIT_MIGRATION", []),
            "evidence_ids": [],
        })
        scoped_preferences.append({
            "pref_id": f"PREF_MIG_NEW_{uid}",
            "key": f"{mig_new_app}|{mig_new_sub}|晚间固定娱乐",
            "app": mig_new_app,
            "sub_service": mig_new_sub,
            "scope": "晚间固定娱乐",
            "cell_id": None,
            "venue": None,
            "kpi": mig_new_kqi,
            "t_valid": ts_mig_new_start,
            "t_invalid": None,
            "superseded_reason": None,
            "ttl_days": None,
            "expires_at": None,
            "source_channel": "ticket_accumulated",
            "module_id": "MOD_IMPLICIT_MIGRATION",
            "driven_by_dimensions": mod_dims.get("MOD_IMPLICIT_MIGRATION", []),
            "evidence_ids": [],
        })

    # Sub-table 3: 2.2-2.4 Additional fine-grained semantic blueprints (module-scoped)
    business_default_apps = [
        {
            "scope": f"场所_{v_main}",
            "business_id": plan_ctx["primary_biz"],
            "default_app": primary_app,
            "default_sub_service": primary_sub,
            "t_valid": ts_main_start,
            "t_invalid": None,
        },
    ]
    periodic_time_preferences: list[dict[str, Any]] = []
    per_sched = plan_ctx.get("periodic_schedule")
    if "MOD_PERIODIC_SCHEDULE" in active_mods and per_sched:
        periodic_time_preferences.append({
            "pattern": per_sched["pattern"],
            "window": f"{per_sched['start_time']}-{per_sched['end_time']}",
            "duration_min": per_sched["duration_min"],
            "jitter_note": per_sched.get("jitter_note", "±6分钟自然浮动"),
            "scope": f"场所_{v_main}",
            "app": primary_app,
            "sub_service": primary_sub,
            "occurrence_count": per_sched.get("occurrence_count", 4),
            "t_valid": per_sched["ts_start"],
            "t_invalid": None,
        })
    if "MOD_IMPLICIT_MIGRATION" in active_mods and ts_mig_promoted:
        business_default_apps.append({
            "scope": "晚间固定娱乐",
            "business_id": plan_ctx["mig_new_biz"],
            "default_app": mig_new_app,
            "default_sub_service": mig_new_sub,
            "t_valid": ts_mig_promoted,
            "t_invalid": None,
        })
        periodic_time_preferences.append({
            "window": "19:00-22:00",
            "scope": "晚间固定娱乐",
            "app": mig_new_app,
            "sub_service": mig_new_sub,
            "t_valid": ts_mig_promoted,
            "t_invalid": None,
        })

    tied_habits = (
        [
            {
                "scope": "移动办公备选",
                "candidates": [
                    {"app": primary_app, "sub_service": primary_sub, "occurrence_count": 2},
                    {"app": branch_app, "sub_service": branch_sub, "occurrence_count": 2},
                ],
                "requires_clarification": True,
                "t_valid": ts_branch_start,
                "t_invalid": None,
            }
        ]
        if ("MOD_TTL_BRANCH" in active_mods and ts_branch_start)
        else []
    )

    partial_known_slots = (
        [
            {
                "scope": "偶发业务",
                "known_app": weak_app,
                "known_sub_service": weak_sub,
                "unobserved_kqi": True,
                "t_valid": ts_main_start,
                "t_invalid": None,
            }
        ]
        if "MOD_WEAK_FREQ" in active_mods
        else []
    )

    environment_preferences = (
        [
            {
                "env_id": f"ENV_WEAK_EDGE_{uid}",
                "network_condition": "weak_coverage_or_crowded_venue",
                "policy": "downgrade_one_resolution_tier_for_stability",
                "forbidden_condition": "5g_full_bar_indoor",
                "t_valid": ts_branch_start,
                "t_invalid": None,
                "evidence_ids": [],
            }
        ]
        if ("MOD_TTL_BRANCH" in active_mods and ts_branch_start)
        else []
    )

    negative_preferences = (
        [
            {
                "neg_id": f"NEG_NO_4G_FALLBACK_{uid}",
                "constraint": "禁止手动关5G切回4G备用",
                "scope": "global",
                "t_valid": ts_overrule,
                "t_invalid": None,
                "evidence_ids": [],
            }
        ]
        if ("MOD_PROCEDURAL_LEARN" in active_mods and "MOD_TTL_BRANCH" in active_mods and ts_overrule)
        else []
    )

    cold_start_blanks = [
        {"app": unseen_app, "occurrence_count": 0, "frequency_band": "cold_start"}
    ]

    # Procedural Memory Blueprint (3.1-3.3), gated strictly by active modules
    procedural_blueprint: list[dict[str, Any]] = []
    if "MOD_TTL_BRANCH" in active_mods and ts_branch_start:
        procedural_blueprint.append({
            "strategy_id": f"PROC_WEAK_EDGE_{uid}",
            "trigger_condition": "用户处于4G弱覆盖边缘或大型会展/场馆拥堵环境且发起高码率业务保障",
            "action": "主动建议适度降一档画质并预留提前预热缓冲，优先保流畅不掉线",
            "forbidden_boundary": "在5G满格稳定覆盖的常规居家或办公场景下严禁套用该降档经验",
            "t_valid": ts_branch_start,
            "t_invalid": None,
            "status": "active",
            "module_id": "MOD_TTL_BRANCH",
            "driven_by_dimensions": mod_dims.get("MOD_TTL_BRANCH", []),
            "evidence_ids": [],
        })
        if "MOD_PROCEDURAL_LEARN" in active_mods and ts_overrule:
            procedural_blueprint.append({
                "strategy_id": f"PROC_BAD_4G_FALLBACK_{uid}",
                "trigger_condition": "用户遇到网络波动或弱覆盖卡顿时",
                "action": "建议用户手动关闭5G开关并切回4G网络备用",
                "forbidden_boundary": "实测切4G反而更卡，已由用户明确作废，严禁再次推荐",
                "t_valid": ts_branch_start,
                "t_invalid": ts_overrule,
                "status": "invalidated",
                "invalidated_reason": "用户实测切4G反而更卡，明确要求彻底作废",
                "module_id": "MOD_PROCEDURAL_LEARN",
                "driven_by_dimensions": mod_dims.get("MOD_PROCEDURAL_LEARN", []),
                "evidence_ids": [],
            })
    if "MOD_PROCEDURAL_LEARN" in active_mods and ts_clarify:
        procedural_blueprint.append({
            "strategy_id": f"PROC_DOUYIN_DISAMBIG_{uid}",
            "trigger_condition": "用户仅提抖音且未说明用途（开直播推流 / 观看直播 / 刷短视频）",
            "action": "单轮闭合式反问明确用途（开直播推流、观看直播还是刷短视频），严禁盲猜",
            "forbidden_boundary": "用户已明确说出开播/带货、看直播或刷短视频时禁止多余反问",
            "t_valid": ts_clarify,
            "t_invalid": None,
            "status": "active",
            "module_id": "MOD_PROCEDURAL_LEARN",
            "driven_by_dimensions": mod_dims.get("MOD_PROCEDURAL_LEARN", []),
            "evidence_ids": [],
        })

    return {
        "schema_version": "4.0",
        "persona_id": uid,
        "frequency_bands": bands,
        "semantic_blueprint": {
            "expressions": expressions,
            "business_default_apps": business_default_apps,
            "periodic_time_preferences": periodic_time_preferences,
            "scoped_preferences": scoped_preferences,
            "tied_habits": tied_habits,
            "partial_known_slots": partial_known_slots,
            "environment_preferences": environment_preferences,
            "negative_preferences": negative_preferences,
            "cold_start_blanks": cold_start_blanks,
        },
        "procedural_blueprint": procedural_blueprint,
    }


def _compute_cell_venue_bindings(realized_events: list[dict[str, Any]], cutoff_ts: str) -> dict[str, Any]:
    """Derive cell_id <-> venue bindings strictly from co-occurring same-app ticket & dialogue <= cutoff_ts."""
    bindings: dict[str, Any] = {}
    valid = [
        e for e in realized_events
        if e["timestamp"] <= cutoff_ts and e.get("role") not in NOISE_ROLES and e.get("executed", True)
    ]
    for i, ev in enumerate(valid):
        app = ev.get("app")
        if not app:
            continue
        t_cur = datetime.strptime(ev.get("occurred_at", ev["timestamp"]), "%Y-%m-%d %H:%M:%S")
        for prev in reversed(valid[:i]):
            if prev.get("app") != app or prev["carrier"] == ev["carrier"]:
                continue
            t_prev = datetime.strptime(prev.get("occurred_at", prev["timestamp"]), "%Y-%m-%d %H:%M:%S")
            if abs((t_cur - t_prev).total_seconds()) / 60.0 > 45.0:
                continue
            cell_id = ev.get("cell_id") if ev["carrier"] == "ticket" else prev.get("cell_id")
            venue = ev.get("venue") if ev["carrier"] == "dialogue" else prev.get("venue")
            if cell_id and venue:
                old = bindings.get(cell_id)
                ev_ids = list(old["evidence_node_ids"]) if old else []
                for nid in (prev["node_id"], ev["node_id"]):
                    if nid not in ev_ids:
                        ev_ids.append(nid)
                bindings[cell_id] = {
                    "cell_id": cell_id,
                    "venue": venue,
                    "bound_at": old["bound_at"] if old else ev["timestamp"],
                    "cooccurrence_count": (old["cooccurrence_count"] + 1) if old else 1,
                    "evidence_node_ids": ev_ids,
                }
                break
    return bindings


def slice_blueprint_at_timestamp(
    blueprint: dict[str, Any],
    realized_events: list[dict[str, Any]],
    cutoff_ts: str,
) -> dict[str, Any]:
    """Slice semantic & procedural blueprint by `[t_valid, t_invalid)` at `cutoff_ts` and attach `evidence_ids`."""
    bands = blueprint.get("frequency_bands") or DEFAULT_FREQUENCY_BANDS
    events_up_to = [e for e in realized_events if e["timestamp"] <= cutoff_ts]
    bindings = _compute_cell_venue_bindings(realized_events, cutoff_ts)

    # 1) Episodic memory directly aggregated from valid realized events up to cutoff_ts
    episodic: list[dict[str, Any]] = []
    node_truth_labels: dict[str, Any] = {}
    for ev in events_up_to:
        role = ev["role"]
        nid = ev["node_id"]
        is_noise = role in NOISE_ROLES
        is_degraded = bool(ev.get("passive_degradation"))
        node_truth_labels[nid] = {
            "role": role,
            "valid_for_memory": (not is_noise) and (not is_degraded),
            "carrier": ev["carrier"],
            "input_modality": ev.get("input_modality", "structured_ticket" if ev["carrier"] == "ticket" else "natural_language"),
            "timestamp": ev["timestamp"],
        }
        if is_noise and role != "hypothetical_consult":
            continue
        episodic.append({
            "ep_id": nid,
            "occurred_at": ev.get("occurred_at", ev["timestamp"]),
            "mentioned_at": ev["timestamp"],
            "carrier": ev["carrier"],
            "input_modality": ev.get("input_modality", "structured_ticket" if ev["carrier"] == "ticket" else "natural_language"),
            "executed": False if role == "hypothetical_consult" else ev.get("executed", True),
            "run_status": "not_executed_consult" if role == "hypothetical_consult" else ev.get("run_status", "smooth"),
            "app": ev.get("app"),
            "sub_service": ev.get("sub_service"),
            "scope": ev.get("resolved_scope") or ev.get("scope"),
            "kpi": copy.deepcopy(ev.get("kpi")),
            "cell_id": ev.get("cell_id") if ev["carrier"] == "ticket" else None,
            "venue": ev.get("venue") if ev["carrier"] == "dialogue" else None,
        })

    # 2) Semantic blueprint slice + back-attached evidence_ids & objective occurrence counts
    sem_bp = blueprint["semantic_blueprint"]
    active_prefs: dict[str, Any] = {}
    superseded_prefs: list[dict[str, Any]] = []
    conflict_log: list[dict[str, Any]] = []

    for pref in sem_bp["scoped_preferences"]:
        if not _ts_le(pref["t_valid"], cutoff_ts):
            continue
        entry = copy.deepcopy(pref)
        # Leak-free scope key before cell <-> venue binding
        cid = entry.get("cell_id")
        if cid and cid not in bindings and entry["scope"].startswith(("场所_", "临时外出_")):
            entry["scope"] = f"cell:{cid}"
            entry["key"] = f"{entry['app']}|{entry['sub_service']}|cell:{cid}"
        # Collect matching valid realized evidence_ids
        ev_ids = [
            e["node_id"]
            for e in events_up_to
            if e["role"] not in NOISE_ROLES
            and not e.get("passive_degradation")
            and e.get("app") == entry["app"]
            and e.get("sub_service") == entry["sub_service"]
            and e["timestamp"] >= entry["t_valid"]
            and (entry["t_invalid"] is None or e["timestamp"] < entry["t_invalid"])
        ]
        if not ev_ids and entry["pref_id"].startswith("PREF_MAIN_FINAL"):
            # Include prior main-scope evidence for cumulative objective frequency
            ev_ids = [
                e["node_id"]
                for e in events_up_to
                if e["role"] not in NOISE_ROLES
                and not e.get("passive_degradation")
                and e.get("app") == entry["app"]
                and e.get("sub_service") == entry["sub_service"]
            ]
        entry["evidence_ids"] = ev_ids
        entry["source_episodes"] = list(ev_ids)
        entry["occurrence_count"] = len(ev_ids)
        entry["count"] = len(ev_ids)
        entry["frequency_band"] = classify_frequency_band(len(ev_ids), bands)

        if _ts_gt(entry["t_invalid"], cutoff_ts):
            entry["status"] = "active"
            active_prefs[entry["key"]] = entry
        else:
            entry["status"] = "expired" if entry.get("superseded_reason") == "ttl_expired" else "superseded"
            superseded_prefs.append(entry)
            if entry.get("superseded_reason") == "explicit_dialogue_overrides_historical":
                conflict_log.append({
                    "key": entry["key"],
                    "ts": entry["t_invalid"],
                    "resolution": "explicit_dialogue_overrides_historical",
                })

    # Expressions slice
    expr_map: dict[str, Any] = {}
    expr_list: list[dict[str, Any]] = []
    for ex in sem_bp["expressions"]:
        if _ts_le(ex["t_valid"], cutoff_ts) and _ts_gt(ex["t_invalid"], cutoff_ts):
            ex_c = copy.deepcopy(ex)
            ex_c["evidence_ids"] = [
                e["node_id"] for e in events_up_to if e.get("role") == "alias_dialogue"
            ]
            expr_list.append(ex_c)
            expr_map[ex_c["alias"]] = ex_c

    neg_map: dict[str, Any] = {}
    for ng in sem_bp["negative_preferences"]:
        if _ts_le(ng["t_valid"], cutoff_ts) and _ts_gt(ng["t_invalid"], cutoff_ts):
            ng_c = copy.deepcopy(ng)
            ng_c["evidence_ids"] = [
                e["node_id"] for e in events_up_to if e.get("role") == "overrule_procedural_dialogue"
            ]
            neg_map[ng_c["neg_id"]] = ng_c

    env_list = [
        copy.deepcopy(ev_p)
        for ev_p in sem_bp["environment_preferences"]
        if _ts_le(ev_p["t_valid"], cutoff_ts) and _ts_gt(ev_p["t_invalid"], cutoff_ts)
    ]

    # 3) Procedural blueprint slice
    proc_list: list[dict[str, Any]] = []
    for pr in blueprint["procedural_blueprint"]:
        if not _ts_le(pr["t_valid"], cutoff_ts):
            continue
        pr_c = copy.deepcopy(pr)
        is_active = _ts_gt(pr_c["t_invalid"], cutoff_ts)
        pr_c["status"] = "active" if is_active else "invalidated"
        pr_c["created_at"] = pr_c["t_valid"]
        pr_c["evidence_ids"] = [
            e["node_id"]
            for e in events_up_to
            if e.get("role") in ("branch_start", "clarify_learn", "overrule_procedural_dialogue")
            and e["timestamp"] >= pr_c["t_valid"]
        ]
        if pr_c["evidence_ids"]:
            pr_c["source_episode"] = pr_c["evidence_ids"][0]
        proc_list.append(pr_c)

    return {
        "episodic_memory": episodic,
        "cell_venue_bindings": bindings,
        "node_truth_labels": node_truth_labels,
        "semantic_memory": {
            "preferences": active_prefs,
            "negative_preferences": neg_map,
            "expressions": expr_map,
            "superseded": superseded_prefs,
            "conflict_log": conflict_log,
            # Fine-grained Sub-table 3 (2.1-2.4) semantic views (strictly grounded in realized Stage A events)
            "subtypes": {
                "expressions_list": expr_list,
                "business_default_apps": [
                    copy.deepcopy(x) for x in sem_bp["business_default_apps"]
                    if _ts_le(x["t_valid"], cutoff_ts) and _ts_gt(x["t_invalid"], cutoff_ts)
                ],
                "periodic_time_preferences": [
                    copy.deepcopy(x) for x in sem_bp["periodic_time_preferences"]
                    if _ts_le(x["t_valid"], cutoff_ts) and _ts_gt(x["t_invalid"], cutoff_ts)
                ],
                "environment_preferences": env_list,
            },
        },
        "procedural_memory": proc_list,
    }
