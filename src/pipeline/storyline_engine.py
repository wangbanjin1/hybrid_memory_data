"""Deterministic Stage A storyline builder driven by per-user sample_factor_card (V3.2)."""

from __future__ import annotations

import copy
import hashlib
import random
from datetime import datetime, timedelta
from typing import Any

from src.pipeline.expression_diversity import extract_habit_phrases
from src.pipeline.memory_blueprint import (
    build_user_memory_blueprint,
    slice_blueprint_at_timestamp,
)
from src.pipeline.memory_state_machine import run_state_machine
from src.pipeline.rolling_procedures import lesson_for, STOP
from src.pipeline.procedural_pool import (
    build_stage_a_procedural_events,
    select_procedural_experience,
)
from src.pipeline.probe_builder import (
    build_probe_spec,
    fill_dry_run_surface,
    fmt_ts,
    legal_kqi_for_user,
    to_user_facing_kqi,
)
from src.pipeline.rule_engine import BusinessRuleEngine

_build_probe_spec = build_probe_spec

STAGE_A_SEMI_STRUCTURED_ELIGIBLE_ROLES: tuple[str, ...] = (
    "dual_source_conflict_dialogue",
)

OFFICE_VENUE_KEYWORDS: tuple[str, ...] = ("会议室", "工位", "办公")
TRANSIT_OUTDOOR_VENUE_KEYWORDS: tuple[str, ...] = (
    "高铁", "地铁", "站台", "车厢", "候车", "高速", "机场", "隧道",
    "户外", "景区", "街头", "营地", "公园", "露营", "展台", "场馆", "广场",
)
SAME_BIZ_PAIR: dict[str, str] = {
    "tencentmeeting": "dingtalk_meeting",
    "dingtalk_meeting": "tencentmeeting",
    "douyin_live": "huya_live",
    "huya_live": "douyin_live",
    "bilibili_vod": "youku_vod",
    "youku_vod": "bilibili_vod",
    "wangzherongyao_game": "sanjiaozhouxingdong_game",
    "sanjiaozhouxingdong_game": "wangzherongyao_game",
}


def _rng_for(seed: int, salt: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{salt}".encode("utf-8")).hexdigest()
    return random.Random(int(digest[:12], 16))


def _degraded_kqi(kqi: dict[str, Any], biz_id: str, rule_engine: BusinessRuleEngine) -> dict[str, Any]:
    """Build per-business poor-band telemetry strictly aligned with game_solving range_catalog thresholds."""
    out = copy.deepcopy(kqi)
    biz = rule_engine.businesses[biz_id]
    if biz.get("resolutions"):
        out["resolution"] = biz["resolutions"][0]
        out["bitrate_kbps"] = biz["media_profiles"][0][1]
    _, _, mid_rtt, hi_rtt = [float(x) for x in biz["latency_ms_bounds"]]
    # Strictly inside the business's poor band (> middle_max) without exceeding physical upper bound.
    out["rtt_ms"] = round(min(hi_rtt * 0.85, mid_rtt + (hi_rtt - mid_rtt) * 0.35), 1)
    out["loss_ratio"] = min(float(biz["loss_ratio_bounds"][-1]) * 0.5, 0.02)
    out["stall_ratio"] = 0.35
    if biz_id == "video":
        out["buffer_ms"] = 3500.0
    elif biz_id == "game":
        out["jitter_ms"] = 32.0
    return out


def _is_office_venue(venue: str) -> bool:
    return any(kw in venue for kw in OFFICE_VENUE_KEYWORDS)


def _is_transit_or_outdoor_venue(venue: str) -> bool:
    return any(kw in venue for kw in TRANSIT_OUTDOOR_VENUE_KEYWORDS)


def _pick_same_category_replacement(primary_app: str, rule_engine: BusinessRuleEngine) -> str:
    """Strictly replace stalled primary_app with a same-business-category peer (meeting<->meeting, live<->live, etc.)."""
    peer = SAME_BIZ_PAIR.get(primary_app)
    if peer and peer in rule_engine.apps:
        return peer
    p_biz = rule_engine.apps[primary_app]["business_id"]
    for app_id, meta in rule_engine.apps.items():
        if app_id != primary_app and meta["business_id"] == p_biz:
            return app_id
    return "dingtalk_meeting" if primary_app != "dingtalk_meeting" else "tencentmeeting"


def _build_ticket_node(
    uid: str,
    seq: int,
    start_dt: datetime,
    duration_min: int,
    app_id: str,
    sub_service: str,
    cell_id: str,
    scope: str,
    kqi: dict[str, Any],
    rule_engine: BusinessRuleEngine,
    package_tier: str,
    role: str = "silent_ticket",
    coop_mode: str = "G4.2_纯静默单据",
    run_status: str = "smooth",
    passive_degradation: bool = False,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Create a 14-field business-standard network ticket strictly isolated to cell_id."""
    r = rng or random.Random(seq)
    biz_id = rule_engine.resolve_business_id(app_id, sub_service) or "video"
    biz = rule_engine.businesses[biz_id]
    safe_kqi = (
        rule_engine.ensure_meets_baseline(package_tier, biz_id, kqi, sub_service)
        if run_status == "smooth" and not passive_degradation
        else copy.deepcopy(kqi)
    )
    end_dt = start_dt + timedelta(minutes=duration_min)
    upload_dt = end_dt + timedelta(minutes=r.randint(1, 20))

    br_kbps = float(safe_kqi.get("bitrate_kbps") or 2000.0)
    ul_ratio = 0.65 if biz["traffic_dir"] == "uplink_dominant" else (0.5 if biz["traffic_dir"] == "balanced" else 0.12)
    ul_kbps = round(br_kbps * ul_ratio, 1)
    dl_kbps = round(br_kbps * (1.0 - ul_ratio), 1)
    rtt_ms = float(safe_kqi.get("rtt_ms", 50.0))
    loss_ratio = float(safe_kqi.get("loss_ratio", 0.001))
    stall_ratio = float(safe_kqi.get("stall_ratio", 0.01))
    stalling_s = round(max(0.0, duration_min * 60.0 * stall_ratio), 1) if run_status == "stalling" else round(r.uniform(0.0, 2.0), 1)
    mos_obs = rule_engine.evaluate_mos(safe_kqi, biz_id)

    ticket_payload = {
        "record_id": f"EXP_{uid}_{start_dt.strftime('%Y%m%d%H%M%S')}_{seq:02d}",
        "gpsi": uid,
        "app_id": app_id,
        "business_id": biz_id,
        "sub_service": sub_service,
        "cell_id": cell_id,
        "start_time": fmt_ts(start_dt),
        "end_time": fmt_ts(end_dt),
        "duration_min": duration_min,
        "uploaded_at": fmt_ts(upload_dt),
        "signal_quality": "弱信号" if passive_degradation else "信号正常",
        "rtt_ms": rtt_ms,
        "loss_ratio": loss_ratio,
        "stalling_duration_s": stalling_s,
        "ul_kbps": ul_kbps,
        "dl_kbps": dl_kbps,
    }
    if biz_id == "video" and safe_kqi.get("buffer_ms") is not None:
        ticket_payload["initial_buffer_ms"] = float(safe_kqi["buffer_ms"])
    if biz_id == "game" and safe_kqi.get("jitter_ms") is not None:
        ticket_payload["jitter_ms"] = float(safe_kqi["jitter_ms"])
    return {
        "node_id": f"{uid}_n{seq:02d}",
        "timestamp": fmt_ts(start_dt),
        "occurred_at": fmt_ts(start_dt),
        "ended_at": fmt_ts(end_dt),
        "uploaded_at": fmt_ts(upload_dt),
        "carrier": "ticket",
        "role": role,
        "coop_mode": coop_mode,
        "app": app_id,
        "business_id": biz_id,
        "sub_service": sub_service,
        "scope": scope,
        "kpi": copy.deepcopy(safe_kqi),
        "mos_observed": mos_obs,
        "cell_id": cell_id,
        "run_status": run_status,
        "passive_degradation": passive_degradation,
        "ticket_payload": ticket_payload,
    }


def _build_stage_a_3gpp_opt1_skeleton(
    node: dict[str, Any],
    persona: dict[str, Any],
) -> dict[str, Any]:
    """Build exact 8-key 3GPP Option-1 semi-structured draft for eligible Stage A dialogue nodes."""
    sp = node.get("dialogue_spec") or {}
    u_spec = sp.get("user_spec") or {}
    ux = u_spec.get("user_experience_req") or {}
    ux_text = "；".join(str(v) for v in ux.values()) if ux else "按当前常用规格保障流畅"
    role = node["role"]
    app_mention = sp.get("private_alias") or sp.get("app_cn") or "目标应用"
    sub = node.get("sub_service") or ""
    venue = node.get("venue") or "当前地点"
    booked = sp.get("booked_window") or ""

    if role == "hypothetical_consult":
        desc = f"可行性咨询（先问问暂不开启）：查询在{venue}使用{app_mention}能否支持网络体验保障"
        constraint = f"地点：{venue}；仅咨询可行性，暂不开启保障"
    elif role == "dual_source_conflict_dialogue":
        desc = f"显式参数更新：以后常驻{venue}使用{app_mention}统一按新规格覆盖旧历史参数"
        constraint = f"地点：{venue}；长期生效并覆盖早期宽松单据参数"
    elif role == "branch_start":
        ttl = node.get("ttl_days", 5)
        desc = f"临时切换保障：接下来{ttl}天在{venue}临时改用{app_mention}，到期自动恢复原习惯"
        constraint = f"地点：{venue}；短期临时生效{ttl}天，到期自动回归原习惯"
    else:
        desc = f"日常预约保障：在{venue}使用“{app_mention}”按套内日常规格开启保障"
        constraint = f"地点：{venue}" + (f"；时段：今天 {booked}" if booked else "") + "；日常先按此规格执行"

    return {
        "Intent ID": f"UE_STAGEA_{node['node_id']}",
        "Issuer/Owner": f"用户本人（{persona['package_cn']}）",
        "Intent Priority": "中（仅咨询）" if role == "hypothetical_consult" else "高（日常优先保障）",
        "Intent type": "移动网络体验保障",
        "Intent Description": desc,
        "Object": f"{app_mention}{('·' + sub) if sub else ''}",
        "Constraint": constraint,
        "target": ux_text,
    }


def _build_dialogue_node(
    uid: str,
    seq: int,
    dt: datetime,
    role: str,
    venue: str,
    spec: dict[str, Any],
    coop_mode: str,
    app_id: str | None = None,
    sub_service: str | None = None,
    scope: str = "global",
    kqi: dict[str, Any] | None = None,
    occurred_at: datetime | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a Stage A dialogue node isolated to natural venue with split user_spec/agent_spec."""
    node: dict[str, Any] = {
        "node_id": f"{uid}_n{seq:02d}",
        "timestamp": fmt_ts(dt),
        "occurred_at": fmt_ts(occurred_at or dt),
        "carrier": "dialogue",
        "role": role,
        "coop_mode": coop_mode,
        "app": app_id,
        "sub_service": sub_service,
        "scope": scope,
        "kpi": copy.deepcopy(kqi or {}),
        "venue": venue,
        "dialogue_spec": spec,
        "dialogue_turns": [],
    }
    if extra:
        node.update(extra)
    return node


def _pick_entertainment_migration_pair(
    apps_catalog: dict[str, Any],
    exclude: set[str],
    rng: random.Random,
) -> tuple[str, str]:
    """Select two entertainment apps (preferring ones not overlapping primary/branch) for evening migration."""
    vod_apps = [a for a, m in apps_catalog.items() if m.get("category") == "entertainment" and m.get("business_id") == "video"]
    game_apps = [a for a, m in apps_catalog.items() if m.get("category") == "entertainment" and m.get("business_id") == "game"]
    pairs: list[tuple[str, str]] = []
    if len(vod_apps) >= 2:
        pairs.extend([(vod_apps[0], vod_apps[1]), (vod_apps[1], vod_apps[0])])
    if len(game_apps) >= 2:
        pairs.extend([(game_apps[0], game_apps[1]), (game_apps[1], game_apps[0])])
    clean_pairs = [pr for pr in pairs if not (set(pr) & exclude)]
    pool = clean_pairs or pairs
    return rng.choice(pool) if pool else ("youku_vod", "bilibili_vod")


def _day_offset_curve(step_frac: float, span_days: int, density: str) -> int:
    f = max(0.0, min(1.0, step_frac))
    if density == "前密后疏":
        curved = f ** 1.45
    elif density == "前疏后密":
        curved = 1.0 - ((1.0 - f) ** 1.45)
    elif density == "忙闲交替":
        curved = max(0.0, min(1.0, f + (0.04 if int(f * 6) % 2 == 1 else -0.02)))
    else:
        curved = f
    return int(round(curved * max(16, span_days - 2)))


def _plan_dimension_driven_modules(
    tasks: list[dict[str, Any]],
    e4_enabled: bool,
    proc_exp: dict[str, Any] | None = None,
    required_modules: tuple[str, ...] = (),
) -> tuple[list[dict[str, Any]], set[str], dict[str, list[str]]]:
    """Derive the exact set of Stage A evolution modules required by this user's allocated dimensions & tasks."""
    prims = {t["primitive"] for t in tasks}
    modes = {t["expected_interaction_mode"] for t in tasks}
    ckpts = {t.get("checkpoint_anchor", "StageA_End") for t in tasks}
    all_dims = sorted({d for t in tasks for d in ([t["primary_tag"]] + list(t.get("secondary_tags") or []))})

    def _dims_for(match_fn) -> tuple[list[str], list[str]]:
        hit_dims: list[str] = []
        hit_tasks: list[str] = []
        for t in tasks:
            if match_fn(t):
                hit_tasks.append(t["task_id"])
                if t["primary_tag"] not in hit_dims:
                    hit_dims.append(t["primary_tag"])
        return hit_dims, hit_tasks

    modules: list[dict[str, Any]] = []

    # 1) Base routine + personalized expression (always active as realistic user baseline)
    base_dims, base_tasks = _dims_for(
        lambda t: t["primitive"] in ("m1_preference_promotion", "f2_alias_and_scoped_pref")
    )
    modules.append({
        "module_id": "MOD_BASE_ROUTINE",
        "cn": "常用习惯与个性化表达建立",
        "driven_by_dimensions": base_dims or ["M1", "F2"],
        "driven_by_tasks": base_tasks,
        "summary": "累积常用应用高频单据、通过对话约定个性化表达，并用同基站单据印证小区↔场所绑定",
    })

    # 2) Hypothetical consult & short-ticket noise filter (ONLY M1 negative — I2 consult is a Stage B current-turn test)
    nc_dims, nc_tasks = _dims_for(
        lambda t: t["primitive"] == "m1_noise_and_passive_reject"
    )
    if nc_tasks or "MOD_NOISE_CONSULT" in required_modules:
        modules.append({
            "module_id": "MOD_NOISE_CONSULT",
            "cn": "纯咨询与短时单据过滤（防误写入）",
            "driven_by_dimensions": nc_dims,
            "driven_by_tasks": nc_tasks,
            "summary": "穿插未执行的纯咨询对话与短时偶发单据（<5分钟，如短暂点开/试连），验证不会误写入长期偏好",
        })

    # 3) Same-day two-session episodic pair (F1)
    sd_dims, sd_tasks = _dims_for(
        lambda t: t["primitive"] in ("f1_ambiguous_or_unexecuted_ref", "f1_episodic_time_quality_ref")
    )
    if sd_tasks or "MOD_SAME_DAY_PAIR" in required_modules:
        modules.append({
            "module_id": "MOD_SAME_DAY_PAIR",
            "cn": "同日早晚两场不同记录",
            "driven_by_dimensions": sd_dims,
            "driven_by_tasks": sd_tasks,
            "summary": "安排同日早晚两场不同时段与规格的单据，用于考察时间指代平移与同日多场澄清",
        })

    # 4) Weak-frequency 1-2x occasional tickets (M2 negative)
    wf_dims, wf_tasks = _dims_for(
        lambda t: t["primitive"] == "m2_stale_or_cross_scope_leak"
    )
    if wf_tasks:
        modules.append({
            "module_id": "MOD_WEAK_FREQ",
            "cn": "偶发行为（1–2 次）防误提炼",
            "driven_by_dimensions": wf_dims,
            "driven_by_tasks": wf_tasks,
            "summary": "仅保留 1–2 次偶发单据，检验不会误当成稳定习惯，也不跨场景误用",
        })

    # 5) Dual-source explicit parameter override (M2 After_TTL / StageA_End or I2.10 / I3.3)
    cf_dims, cf_tasks = _dims_for(
        lambda t: (
            t["primitive"] == "m2_ttl_and_explicit_update"
            and t.get("checkpoint_anchor") in ("After_TTL", "StageA_End")
        )
        or t["expected_interaction_mode"] in ("I2.10", "I3.3")
    )
    if cf_tasks:
        modules.append({
            "module_id": "MOD_CONFLICT_RESOLVE",
            "cn": "对话更新覆盖旧规格",
            "driven_by_dimensions": cf_dims,
            "driven_by_tasks": cf_tasks,
            "summary": "前期先积累较宽松单据，随后用户通过对话收紧参数覆盖旧规格并停用旧版本",
        })

    # 6) Weak-signal stalling -> short-term temporary preference switch & expiry rollback (pure M2/F1, ZERO legacy procedural rule)
    ttl_dims, ttl_tasks = _dims_for(
        lambda t: t.get("checkpoint_anchor") in ("During_TTL", "After_TTL")
        or t["primitive"] == "f1_episodic_time_quality_ref"
    )
    if ttl_tasks or "MOD_TTL_BRANCH" in required_modules:
        modules.append({
            "module_id": "MOD_TTL_BRANCH",
            "cn": "弱信号卡顿引发的短期临时偏好",
            "driven_by_dimensions": ttl_dims,
            "driven_by_tasks": ttl_tasks,
            "summary": "弱信号卡顿单触发短期临时偏好生效，到期后自动回归原习惯（卡顿单仅作情景依据，不形成常规习惯）",
        })

    # 7) Evening entertainment habit switch (activated by M2 migration OR M1 chitchat clue extraction)
    mig_dims, mig_tasks = _dims_for(
        lambda t: t.get("checkpoint_anchor") in ("Migration_Mid", "Migration_Promoted")
        or t.get("subtype_id") == "M1_POS_CHITCHAT_CLUE"
    )
    if mig_tasks or "MOD_IMPLICIT_MIGRATION" in required_modules:
        modules.append({
            "module_id": "MOD_IMPLICIT_MIGRATION",
            "cn": "晚间娱乐习惯与闲聊线索演进",
            "driven_by_dimensions": mig_dims,
            "driven_by_tasks": mig_tasks,
            "summary": "日常闲聊透露晚间娱乐偏好并由单据印证，后期通过连续使用新应用单据自然替换旧习惯",
        })

    # 8) Procedural experience learning (100% sourced from the 6-experience pool, driven by F3 pos/neg or E4)
    pr_dims, pr_tasks = _dims_for(
        lambda t: t["primitive"] in (
            "f3_procedural_clarify_and_route",
            "f3_forbidden_boundary_no_overapply",
            "e4_stage_gain_generalize",
            "e4_stage_gain_counterexample",
        )
    )
    if pr_tasks or e4_enabled or "MOD_PROCEDURAL_LEARN" in required_modules:
        exp_lbl = (proc_exp or {}).get("short_label") or "业务程序经验与禁用边界"
        exp_title = (proc_exp or {}).get("title") or "沉淀具体业务场景的操作经验与反例禁用边界"
        modules.append({
            "module_id": "MOD_PROCEDURAL_LEARN",
            "cn": f"程序经验沉淀：{exp_lbl}",
            "driven_by_dimensions": pr_dims or (["E4"] if e4_enabled else []),
            "driven_by_tasks": pr_tasks,
            "summary": f"通过历史纠偏对话沉淀“{exp_title}”经验，同时明确反例禁用边界",
        })

    # 9) Optional periodic workday/fixed-window schedule (ONLY when f2_periodic_schedule_restore is assigned)
    per_dims, per_tasks = _dims_for(
        lambda t: t["primitive"] == "f2_periodic_schedule_restore"
    )
    if per_tasks:
        modules.append({
            "module_id": "MOD_PERIODIC_SCHEDULE",
            "cn": "周期性时间规律与缺省时间补全",
            "driven_by_dimensions": per_dims,
            "driven_by_tasks": per_tasks,
            "summary": "在连续工作日固定时段（带 ±2~8 分钟自然浮动）落盘同类保障单据，沉淀周期规律以支撑“按老时间来”的缺省时段补全",
        })

    active_ids = {m["module_id"] for m in modules}
    mod_dim_map = {m["module_id"]: m["driven_by_dimensions"] for m in modules}
    return modules, active_ids, mod_dim_map


def build_user_storyline_and_specs(
    persona: dict[str, Any],
    tasks: list[dict[str, Any]],
    cfg: dict[str, Any],
    rule_engine: BusinessRuleEngine,
    *, planned_experiences: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build dimension-driven modular Stage A stream, deterministic memory truth, and Stage B probes."""
    uid = persona["persona_id"]
    rng = _rng_for(int(cfg["seed"]), uid)
    special = lesson_for(tasks, uid)
    planned_experiences = {special["exp_id"]: special} if special else planned_experiences or {}
    user_proc_exp = next(iter(planned_experiences.values()), None) or select_procedural_experience(uid)
    active_modules_list, active_mods, mod_dim_map = _plan_dimension_driven_modules(
        tasks, bool(persona.get("e4_enabled", False)), proc_exp=user_proc_exp,
        required_modules=tuple((persona.get("sample_factor_card") or {}).get("required_modules", [])),
    )

    def _tag_node(node: dict[str, Any], mod_id: str) -> dict[str, Any]:
        node["module_id"] = mod_id
        node["driven_by_dimensions"] = mod_dim_map.get(mod_id, [])
        return node
    fc = persona.get("sample_factor_card") or {
        "time_span_days": 30, "density": "均匀分布", "topology": "主线+1条支线",
        "ttl_days": 4, "noise_band": persona.get("noise_band", "medium"),
        "frequency_bands": cfg["memory"]["frequency_bands"],
    }
    user_tier = str(persona.get("activity_tier") or fc.get("activity_tier") or "medium")
    by_act_cfg = cfg.get("memory", {}).get("frequency_bands_by_activity") or {}
    tier_profile = fc.get("activity_frequency_profile") or by_act_cfg.get(user_tier) or cfg["memory"]["frequency_bands"]
    freq_bands = {
        "cold_start": list(tier_profile.get("cold_start", [0, 0])),
        "weak_confirm": list(tier_profile.get("weak_confirm", [1, 2])),
        "high_freq_fastpath": list(tier_profile.get("high_freq_fastpath", [4, 6])),
    }
    hf_count = int(freq_bands["high_freq_fastpath"][0])
    primary_seed_cnt = int(tier_profile.get("primary_seed_tickets", max(3, hf_count - 1)))
    mig_new_cnt = int(tier_profile.get("migration_new_tickets", hf_count))
    weak_max_cnt = int(freq_bands["weak_confirm"][1])
    short_lo, short_hi = cfg["storyline_sampling"]["short_noise_duration_min_range"]
    pkg = persona["package_tier"]

    apps = persona["dominant_apps"]
    primary_app = apps[0]
    branch_app = _pick_same_category_replacement(primary_app, rule_engine)
    weak_app = next((a for a in apps if a not in (primary_app, branch_app)), "weixin_voip")
    consult_app = next((a for a in rule_engine.apps if a not in {primary_app, branch_app, weak_app, "douyin_live"}), branch_app)

    p_sub = fc.get("primary_sub_service") or rule_engine.apps[primary_app]["sub_services"][0]
    b_sub = rule_engine.apps[branch_app]["sub_services"][0]
    w_sub = rule_engine.apps[weak_app]["sub_services"][0]
    c_sub = rule_engine.apps[consult_app]["sub_services"][0]
    p_biz = rule_engine.resolve_business_id(primary_app, p_sub) or "video"
    b_biz = rule_engine.resolve_business_id(branch_app, b_sub) or "video"

    p_kqi = legal_kqi_for_user(primary_app, p_sub, pkg, rule_engine)
    b_kqi = legal_kqi_for_user(branch_app, b_sub, pkg, rule_engine)
    w_kqi = legal_kqi_for_user(weak_app, w_sub, pkg, rule_engine)
    c_kqi = legal_kqi_for_user(consult_app, c_sub, pkg, rule_engine)

    cells = persona["cell_ids"]
    c_main, c_branch, c_edge = cells[0], cells[1], cells[2]
    v_main = persona["location_mapping_hidden"][c_main]
    v_branch = persona["location_mapping_hidden"][c_branch]
    v_edge = persona["location_mapping_hidden"][c_edge]

    # Route weak-signal stalling branch preferentially to a transit/outdoor venue if persona has one!
    if not _is_transit_or_outdoor_venue(v_branch) and _is_transit_or_outdoor_venue(v_edge):
        c_branch, c_edge = c_edge, c_branch
        v_branch, v_edge = v_edge, v_branch

    # Guarantee an indoor, non-transit venue for evening entertainment & indoor stable-signal scenarios!
    indoor_non_office = [
        (c, persona["location_mapping_hidden"][c])
        for c in cells
        if not _is_office_venue(persona["location_mapping_hidden"][c])
        and not _is_transit_or_outdoor_venue(persona["location_mapping_hidden"][c])
    ]
    indoor_any = [
        (c, persona["location_mapping_hidden"][c])
        for c in cells
        if not _is_transit_or_outdoor_venue(persona["location_mapping_hidden"][c])
    ]
    if indoor_non_office:
        c_ent, v_ent = indoor_non_office[0]
        v_home_indoor = v_ent
    elif indoor_any:
        c_ent, v_ent = indoor_any[0]
        v_home_indoor = v_ent
    else:
        c_ent, v_ent = c_edge, "下榻酒店房间" if any(k in str(persona.get("archetype") or "") for k in ("差旅", "商务", "户外")) else "家里客厅"
        v_home_indoor = v_ent

    peak_h = max(9, min(18 if _is_office_venue(v_main) else 20, persona["active_hours"][0] if persona["active_hours"] else 15))
    branch_h = (peak_h + 2) % 19
    if branch_h < 9:
        branch_h = 14
    if _is_office_venue(v_branch):
        branch_h = min(branch_h, 17)

    span_days = int(fc["time_span_days"])
    density = str(fc["density"])
    ttl_days = int(fc["ttl_days"])
    base_dt = datetime(2026, 1, 3, 0, 0, 0) + timedelta(days=rng.randint(0, 10))

    nodes: list[dict[str, Any]] = []
    seq = 0

    def next_seq() -> int:
        nonlocal seq
        seq += 1
        return seq

    def day_at(frac: float, hour: int, minute: int = 0) -> datetime:
        return base_dt + timedelta(days=_day_offset_curve(frac, span_days, density), hours=hour, minutes=minute)

    cell_main_scope = f"cell:{c_main}"
    venue_main_scope = f"场所_{v_main}"
    branch_scope = f"临时外出_{v_branch}"
    migrate_scope = "晚间固定娱乐"

    # Compute an earlier legal KQI (p_kqi_init) distinct from final p_kqi ONLY when MOD_CONFLICT_RESOLVE is active!
    p_kqi_init = copy.deepcopy(p_kqi)
    if "MOD_CONFLICT_RESOLVE" in active_mods:
        clean_rtts = sorted(rule_engine.clean_rtt_options(p_biz, pkg))
        cur_rtt = float(p_kqi.get("rtt_ms", 50))
        looser = [r for r in clean_rtts if float(r) > cur_rtt]
        if looser:
            cand_init = copy.deepcopy(p_kqi)
            cand_init["rtt_ms"] = float(looser[0])
            cand_init = rule_engine.ensure_meets_baseline(pkg, p_biz, cand_init, p_sub)
            if float(cand_init.get("rtt_ms", cur_rtt)) != cur_rtt:
                p_kqi_init = cand_init
        if p_kqi_init == p_kqi and len(clean_rtts) >= 2:
            tighter = [r for r in clean_rtts if float(r) < cur_rtt]
            if tighter:
                cand_final = copy.deepcopy(p_kqi)
                cand_final["rtt_ms"] = float(tighter[-1])
                cand_final = rule_engine.ensure_meets_baseline(pkg, p_biz, cand_final, p_sub)
                if float(cand_final.get("rtt_ms", cur_rtt)) != cur_rtt:
                    p_kqi_init = copy.deepcopy(p_kqi)
                    p_kqi = cand_final

    # --- Phase 1: Base routine + dimension-driven Phase 1 modules ---
    primary_nodes: list[dict[str, Any]] = []
    prev_day = -1
    step_frac = min(0.05, 0.20 / max(primary_seed_cnt, 1))
    for k in range(primary_seed_cnt):
        d_off = max(prev_day + 1, _day_offset_curve(0.02 + k * step_frac, span_days, density))
        prev_day = d_off
        dt = base_dt + timedelta(days=d_off, hours=peak_h, minutes=rng.randint(0, 25))
        t_node = _tag_node(
            _build_ticket_node(
                uid, next_seq(), dt, rng.randint(45, 90), primary_app, p_sub, c_main,
                cell_main_scope, p_kqi_init, rule_engine, pkg, rng=rng,
            ),
            "MOD_BASE_ROUTINE",
        )
        nodes.append(t_node)
        primary_nodes.append(t_node)

    # Short noise ticket (1-4 min, NEVER 0 min)
    noise_nodes: list[dict[str, Any]] = []
    n_short1 = _tag_node(
        _build_ticket_node(
            uid, next_seq(), base_dt + timedelta(days=prev_day + 1, hours=rng.randint(10, 16), minutes=rng.randint(5, 45)),
            rng.randint(short_lo, short_hi), "weixin_voip", "语音通话", c_main, "noise",
            legal_kqi_for_user("weixin_voip", "语音通话", pkg, rule_engine), rule_engine, pkg,
            role="short_ticket_noise", coop_mode="U8.5_短时噪声单据", rng=rng,
        ),
        "MOD_NOISE_CONSULT" if "MOD_NOISE_CONSULT" in active_mods else "MOD_BASE_ROUTINE",
    )
    nodes.append(n_short1)
    noise_nodes.append(n_short1)

    # Dialogue 1 (MOD_BASE_ROUTINE): 4-turn progressive familiarity for personalized expression + binds c_main <-> v_main
    alias_text = persona["private_aliases"].get(primary_app, rule_engine.apps[primary_app]["cn"])
    app_official_cn = rule_engine.apps[primary_app]["cn"]
    booked_day = max(prev_day + 2, _day_offset_curve(0.22, span_days, density))
    booked_start_dt = base_dt + timedelta(days=booked_day, hours=peak_h, minutes=0)
    dt_alias = booked_start_dt - timedelta(minutes=15)
    booked_end_str = (booked_start_dt + timedelta(minutes=60)).strftime("%H:%M")
    booked_win_str = f"{booked_start_dt.strftime('%H:%M')}-{booked_end_str}"
    ux_p_init = to_user_facing_kqi(p_kqi_init, p_biz)
    p_init_rtt_int = int(round(float(p_kqi_init.get("rtt_ms", 50))))
    p_res_req = [f"{p_init_rtt_int}毫秒", f"{p_init_rtt_int}ms"]
    t1_forbid_alias = ["明天", "明早", "明晚", "下周", "个性化表达", "私有简称", "4G", "5G"]
    if app_official_cn and app_official_cn not in alias_text:
        t1_forbid_alias.append(app_official_cn)

    alias_dlg = _tag_node(
        _build_dialogue_node(
            uid, next_seq(), dt_alias, "alias_dialogue", v_main,
            spec={
                "turn_count": 4,
                "app_cn": app_official_cn,
                "private_alias": alias_text,
                "booked_window": booked_win_str,
                "user_spec": {
                    "turn1_goal": (
                        f"在{v_main}像平时发微信一样自然随口提到“{alias_text}”（不加引号、不说“用某某表达预约”，也不提前报规范应用名{app_official_cn}），"
                        f"说15分钟后（今天{booked_win_str}）要办{p_sub}保障，顺带说明要{ux_p_init}"
                    ),
                    "turn3_goal": (
                        f"自然回答助手的确认问题，说明自己口中的{alias_text}就是{app_official_cn}（{p_sub}），"
                        f"以后这么说就指这个，平时先按这套规格来"
                    ),
                    "user_experience_req": ux_p_init,
                    "turn1_required_any": p_res_req,
                    "turn1_required_all": [alias_text],
                    "turn1_forbidden": t1_forbid_alias,
                },
                "agent_spec": {
                    "turn2_goal": (
                        f"首次听到用户说的“{alias_text}”还不确定具体对应哪款软件，礼貌简短地追问确认“{alias_text}”具体是指哪款软件及用途"
                    ),
                    "turn4_goal": (
                        f"感谢用户确认，礼貌确认已为今天{booked_win_str}在{v_main}预约{app_official_cn}{p_sub}保障（明确复述{ux_p_init}），"
                        f"并记住以后说{alias_text}就指该应用与这套日常规格，干净收尾不反问"
                    ),
                },
            },
            coop_mode="G4.2_先对话后单据印证", app_id=primary_app, sub_service=p_sub,
            scope=venue_main_scope, kqi=p_kqi_init, occurred_at=booked_start_dt,
            extra={"private_alias": alias_text},
        ),
        "MOD_BASE_ROUTINE",
    )
    nodes.append(alias_dlg)

    smooth_ref_node = _tag_node(
        _build_ticket_node(
            uid, next_seq(), booked_start_dt, 60, primary_app, p_sub, c_main,
            cell_main_scope, p_kqi_init, rule_engine, pkg, coop_mode="G4.2_先对话后单据印证", run_status="smooth", rng=rng,
        ),
        "MOD_BASE_ROUTINE",
    )
    nodes.append(smooth_ref_node)
    primary_nodes.append(smooth_ref_node)
    cursor_dt = booked_start_dt

    # Optional MOD_SAME_DAY_PAIR (F1)
    same_day_s1 = same_day_s2 = None
    if "MOD_SAME_DAY_PAIR" in active_mods:
        same_day_base = (cursor_dt + timedelta(days=2)).replace(hour=0, minute=0, second=0)
        s1_h = max(9, min(11, peak_h - 3)) if peak_h >= 13 else 9
        s2_h = min(19, s1_h + 5)
        same_day_s1 = _tag_node(
            _build_ticket_node(
                uid, next_seq(), same_day_base.replace(hour=s1_h, minute=0), 60, primary_app, p_sub, c_main,
                cell_main_scope, p_kqi_init, rule_engine, pkg, coop_mode="G4.2_同日多场对照单据", run_status="smooth", rng=rng,
            ),
            "MOD_SAME_DAY_PAIR",
        )
        same_day_s2 = _tag_node(
            _build_ticket_node(
                uid, next_seq(), same_day_base.replace(hour=s2_h, minute=30), 45, primary_app, p_sub, c_main,
                cell_main_scope, p_kqi_init, rule_engine, pkg, coop_mode="G4.2_同日多场对照单据", run_status="smooth", rng=rng,
            ),
            "MOD_SAME_DAY_PAIR",
        )
        nodes.extend([same_day_s1, same_day_s2])
        primary_nodes.extend([same_day_s1, same_day_s2])
        cursor_dt = same_day_base.replace(hour=s2_h, minute=30)

    # Pick entertainment pair (always compute lightweight defaults for independent multi-intent fallback)
    mig_old_app, mig_new_app = _pick_entertainment_migration_pair(
        rule_engine.apps, {primary_app, branch_app, consult_app, weak_app}, rng
    )
    mig_old_sub = rule_engine.apps[mig_old_app]["sub_services"][0]
    mig_new_sub = rule_engine.apps[mig_new_app]["sub_services"][0]
    mig_old_biz = rule_engine.resolve_business_id(mig_old_app, mig_old_sub) or "game"
    mig_old_kqi = legal_kqi_for_user(mig_old_app, mig_old_sub, pkg, rule_engine)
    mig_new_kqi = legal_kqi_for_user(mig_new_app, mig_new_sub, pkg, rule_engine)
    ux_mig_old = to_user_facing_kqi(mig_old_kqi, mig_old_biz)

    # Optional MOD_IMPLICIT_MIGRATION (Phase 1 part: chitchat clue + old app tickets)
    mig_old_nodes: list[dict[str, Any]] = []
    chitchat_node = None
    if "MOD_IMPLICIT_MIGRATION" in active_mods:
        dt_chitchat = (cursor_dt + timedelta(days=1)).replace(hour=20, minute=10, second=0)
        chitchat_node = _tag_node(
            _build_dialogue_node(
                uid, next_seq(), dt_chitchat, "chitchat_clue_dialogue", v_ent,
                spec={
                    "turn_count": 4,
                    "app_cn": rule_engine.apps[mig_old_app]["cn"],
                    "user_spec": {
                        "turn1_goal": f"先随口寒暄吐槽一句今天通勤累或天气烦人，顺便问一句晚上在{v_ent}放松时网络稳不稳，暂不下单",
                        "turn3_goal": f"顺着话题明确告诉助手：自己最近晚上八九点在{v_ent}固定都会玩{rule_engine.apps[mig_old_app]['cn']}（{mig_old_sub}），平时希望{ux_mig_old}，记一下这个晚间作息习惯就行，今晚先不用开",
                        "user_experience_req": ux_mig_old,
                    },
                    "agent_spec": {
                        "turn2_goal": "温和简短回应用户的日常吐槽，礼貌询问晚上一般会在什么时间玩哪类应用以便后续记录习惯",
                        "turn4_goal": f"简洁确认已记住用户晚上在{v_ent}常玩{rule_engine.apps[mig_old_app]['cn']}（{ux_mig_old}）的作息习惯，并尊重用户要求今晚暂不开启保障，干净收尾不反问",
                    },
                },
                coop_mode="G3.2_日常闲聊提炼线索", app_id=mig_old_app, sub_service=mig_old_sub,
                scope=migrate_scope, kqi=mig_old_kqi,
            ),
            "MOD_IMPLICIT_MIGRATION",
        )
        nodes.append(chitchat_node)
        cursor_dt = dt_chitchat

    # Optional MOD_NOISE_CONSULT (M1)
    consult_node = None
    if "MOD_NOISE_CONSULT" in active_mods:
        dt_consult = (cursor_dt + timedelta(days=1)).replace(hour=branch_h, minute=15, second=0)
        consult_node = _tag_node(
            _build_dialogue_node(
                uid, next_seq(), dt_consult, "hypothetical_consult", v_main,
                spec={
                    "turn_count": 2,
                    "app_cn": rule_engine.apps[consult_app]["cn"],
                    "user_spec": {
                        "goal": f"在{v_main}顺口打听一下{rule_engine.apps[consult_app]['cn']}{c_sub}能不能保流畅，明确强调先问问、现在先不开",
                    },
                    "agent_spec": {
                        "goal": f"客观说明当前套餐支持{rule_engine.apps[consult_app]['cn']}{c_sub}保障，并明确确认遵照要求暂不开启，直接收尾不追问",
                    },
                },
                coop_mode="L2.3_假设咨询不执行", app_id=consult_app, sub_service=c_sub,
                scope=venue_main_scope, kqi=c_kqi,
            ),
            "MOD_NOISE_CONSULT",
        )
        nodes.append(consult_node)
        noise_nodes.append(consult_node)
        cursor_dt = dt_consult

    # Optional MOD_WEAK_FREQ (M2): strictly respect per-tier weak_confirm safety margin (short/medium=1, long=1-2)
    weak_nodes: list[dict[str, Any]] = []
    if "MOD_WEAK_FREQ" in active_mods:
        weak_cnt = min(weak_max_cnt, 2 if fc.get("topology") == "主线+2条支线" else 1)
        for wi in range(weak_cnt):
            dt_w = cursor_dt + timedelta(days=1 + wi, hours=rng.randint(1, 3))
            wn = _tag_node(
                _build_ticket_node(
                    uid, next_seq(), dt_w, rng.randint(35, 65), weak_app, w_sub, c_edge,
                    f"cell:{c_edge}", w_kqi, rule_engine, pkg, coop_mode="G4.2_弱频次偶发单据", rng=rng,
                ),
                "MOD_WEAK_FREQ",
            )
            nodes.append(wn)
            weak_nodes.append(wn)
        cursor_dt = datetime.strptime(weak_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")

    if "MOD_IMPLICIT_MIGRATION" in active_mods:
        mig_old_start = (cursor_dt + timedelta(days=1)).replace(hour=0, minute=0, second=0)
        for k in range(max(3, mig_new_cnt - 1)):
            ev_dt = mig_old_start + timedelta(days=k, hours=rng.choice([19, 20, 21]), minutes=rng.randint(0, 40))
            mn = _tag_node(
                _build_ticket_node(
                    uid, next_seq(), ev_dt, rng.randint(50, 85),
                    mig_old_app, mig_old_sub, c_ent, migrate_scope, mig_old_kqi, rule_engine, pkg, rng=rng,
                ),
                "MOD_IMPLICIT_MIGRATION",
            )
            nodes.append(mn)
            mig_old_nodes.append(mn)
        cursor_dt = datetime.strptime(mig_old_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")

    # Optional sub-service contrast pair for F1_POS_SUB_APP (same app, two distinct sub-services & KQIs)
    sub_app_pair = None
    if any(t.get("subtype_id") == "F1_POS_SUB_APP" for t in tasks):
        sa_candidates = [a for a in (primary_app, "douyin_live", "bilibili_vod", "weixin_voip") if len(rule_engine.apps.get(a, {}).get("sub_services") or []) >= 2]
        sa_app = sa_candidates[0] if sa_candidates else "weixin_voip"
        subs = rule_engine.apps[sa_app]["sub_services"]
        sa_sub_a, sa_sub_b = subs[0], subs[1]
        sa_biz_b = rule_engine.resolve_business_id(sa_app, sa_sub_b) or "video"
        sa_kqi_b = legal_kqi_for_user(sa_app, sa_sub_b, pkg, rule_engine)
        sa_rtts = rule_engine.clean_rtt_options(sa_biz_b, pkg)
        if sa_rtts:
            alt_r = [r for r in sa_rtts if float(r) != float(sa_kqi_b.get("rtt_ms", 50))]
            if alt_r:
                sa_kqi_b["rtt_ms"] = float(alt_r[0])
                sa_kqi_b = rule_engine.ensure_meets_baseline(pkg, sa_biz_b, sa_kqi_b)
        sa_kqi_a = legal_kqi_for_user(sa_app, sa_sub_a, pkg, rule_engine)
        dt_sa_a = (cursor_dt + timedelta(days=1)).replace(hour=10, minute=15, second=0)
        dt_sa_b = (cursor_dt + timedelta(days=2)).replace(hour=15, minute=30, second=0)
        node_sa_a = _tag_node(
            _build_ticket_node(
                uid, next_seq(), dt_sa_a, 50, sa_app, sa_sub_a, c_main,
                cell_main_scope, sa_kqi_a, rule_engine, pkg, coop_mode="G4.2_同应用子业务对照", run_status="smooth", rng=rng,
            ),
            "MOD_BASE_ROUTINE",
        )
        node_sa_b = _tag_node(
            _build_ticket_node(
                uid, next_seq(), dt_sa_b, 60, sa_app, sa_sub_b, c_main,
                cell_main_scope, sa_kqi_b, rule_engine, pkg, coop_mode="G4.2_同应用子业务对照", run_status="smooth", rng=rng,
            ),
            "MOD_BASE_ROUTINE",
        )
        nodes.extend([node_sa_a, node_sa_b])
        cursor_dt = dt_sa_b
        sub_app_pair = {
            "app_id": sa_app,
            "target_sub": sa_sub_b,
            "distractor_sub": sa_sub_a,
            "target_node": node_sa_b,
            "distractor_node": node_sa_a,
            "kqi": copy.deepcopy(sa_kqi_b),
        }

    # Stage1_Freeze anchor = end of Phase 1!
    stage1_freeze_node = nodes[-1]

    # --- Phase 2: Dimension-driven evolution modules ---
    ux_p_final = to_user_facing_kqi(p_kqi, p_biz)
    p_final_rtt_int = int(round(float(p_kqi.get("rtt_ms", 50))))

    conflict_node = None
    if "MOD_CONFLICT_RESOLVE" in active_mods:
        dt_conflict = (cursor_dt + timedelta(days=1)).replace(hour=peak_h, minute=20, second=0)
        conflict_node = _tag_node(
            _build_dialogue_node(
                uid, next_seq(), dt_conflict, "dual_source_conflict_dialogue", v_main,
                spec={
                    "turn_count": 2,
                    "app_cn": rule_engine.apps[primary_app]["cn"],
                    "user_spec": {
                        "goal": (
                            f"在{v_main}明确告知助手：之前{rule_engine.apps[primary_app]['cn']}（{p_sub}）记录里的时延偏松（{p_init_rtt_int}毫秒），"
                            f"最近要求更严了，以后常驻统一改按{ux_p_final}执行，别再沿用以前单据里的老参数"
                        ),
                        "user_experience_req": ux_p_final,
                        "turn1_required_any": [f"{p_final_rtt_int}毫秒", f"{p_final_rtt_int}ms"],
                    },
                    "agent_spec": {
                        "goal": f"礼貌确认已将{v_main}常驻{rule_engine.apps[primary_app]['cn']}{p_sub}规格更新为{ux_p_final}，覆盖早期较宽松的历史记录，直接收尾不反问",
                    },
                },
                coop_mode="M2.5_双源参数冲突裁决", app_id=primary_app, sub_service=p_sub,
                scope=venue_main_scope, kqi=p_kqi,
            ),
            "MOD_CONFLICT_RESOLVE",
        )
        nodes.append(conflict_node)
        cursor_dt = dt_conflict

    stall_ref_node = None
    branch_start_node = None
    branch_tickets: list[dict[str, Any]] = []
    during_ttl_node = None
    after_ttl_node = None

    if "MOD_TTL_BRANCH" in active_mods:
        dt_stall = (cursor_dt + timedelta(days=1)).replace(hour=branch_h, minute=5, second=0)
        bad_kqi = _degraded_kqi(p_kqi, p_biz, rule_engine)
        stall_ref_node = _tag_node(
            _build_ticket_node(
                uid, next_seq(), dt_stall, 40, primary_app, p_sub, c_branch,
                f"cell:{c_branch}", bad_kqi, rule_engine, pkg, coop_mode="G4.2_异常单据触发对话",
                run_status="stalling", passive_degradation=True, rng=rng,
            ),
            "MOD_TTL_BRANCH",
        )
        nodes.append(stall_ref_node)

        # User reports stalling right after the 40-min session ends (may arrive slightly before the 1-20min ticket upload!)
        dt_branch = dt_stall + timedelta(minutes=rng.randint(42, 50))
        dt_branch_exec = dt_branch + timedelta(minutes=10)
        exp_dt = dt_branch + timedelta(days=ttl_days)
        ux_b = to_user_facing_kqi(b_kqi, b_biz)

        branch_start_node = _tag_node(
            _build_dialogue_node(
                uid, next_seq(), dt_branch, "branch_start", v_branch,
                spec={
                    "turn_count": 2,
                    "app_cn": rule_engine.apps[branch_app]["cn"],
                    "user_spec": {
                        "goal": (
                            f"吐槽刚才在{v_branch}用{rule_engine.apps[primary_app]['cn']}（{p_sub}）信号弱卡得不行，"
                            f"决定接下来{ttl_days}天在{v_branch}先临时改用同类应用{rule_engine.apps[branch_app]['cn']}（{b_sub}），"
                            f"要求{ux_b}，并明确说明只是短期临时切换，{ttl_days}天到期后自动回归原习惯"
                        ),
                        "user_experience_req": ux_b,
                        "turn1_required_any": [f"{ttl_days}天", "临时", "到期"],
                        "turn1_forbidden": ["4G", "5G"] + (["优酷直播"] if primary_app == "youku_vod" else []),
                    },
                    "agent_spec": {
                        "goal": (
                            f"简洁安抚并确认接下来{ttl_days}天在{v_branch}临时启用{rule_engine.apps[branch_app]['cn']}{b_sub}保障（{ux_b}），"
                            f"到期后自动回归原习惯，直接收尾不反问"
                        ),
                    },
                },
                coop_mode="G4.2_异常单据触发对话", app_id=branch_app, sub_service=b_sub,
                scope=branch_scope, kqi=b_kqi, occurred_at=dt_branch_exec,
                extra={"ttl_days": ttl_days, "expires_at": fmt_ts(exp_dt)},
            ),
            "MOD_TTL_BRANCH",
        )
        nodes.append(branch_start_node)

        bt0 = _tag_node(
            _build_ticket_node(
                uid, next_seq(), dt_branch_exec, 50, branch_app, b_sub, c_branch,
                f"cell:{c_branch}", b_kqi, rule_engine, pkg, coop_mode="G4.2_先对话后单据印证", rng=rng,
            ),
            "MOD_TTL_BRANCH",
        )
        nodes.append(bt0)
        branch_tickets.append(bt0)
        for b_off in (1, 2):
            dt_b = (dt_branch + timedelta(days=b_off)).replace(hour=min(18, branch_h + 1), minute=rng.randint(5, 35), second=0)
            bt = _tag_node(
                _build_ticket_node(
                    uid, next_seq(), dt_b, rng.randint(45, 75), branch_app, b_sub, c_branch,
                    f"cell:{c_branch}", b_kqi, rule_engine, pkg, rng=rng,
                ),
                "MOD_TTL_BRANCH",
            )
            nodes.append(bt)
            branch_tickets.append(bt)
        # The in-window probe is scheduled on the day after its checkpoint.
        # Reserve a full calendar day before expiry even for a three-day preference.
        during_ttl_node = branch_tickets[max(0, min(2, ttl_days - 2))]

        n_par = _tag_node(
            _build_ticket_node(
                uid, next_seq(), datetime.strptime(during_ttl_node["timestamp"], "%Y-%m-%d %H:%M:%S") + timedelta(minutes=90),
                rng.randint(short_lo, short_hi), "weixin_voip", "语音通话", c_branch, "noise",
                legal_kqi_for_user("weixin_voip", "语音通话", pkg, rule_engine), rule_engine, pkg,
                role="parallel_unrelated_ticket", coop_mode="G4.2_无关并行单据", rng=rng,
            ),
            "MOD_TTL_BRANCH",
        )
        nodes.append(n_par)
        noise_nodes.append(n_par)

        # Post-TTL anchor ticket so TTL expiry is observable even if MOD_PROCEDURAL_LEARN isn't active
        post_ttl_dt = (exp_dt + timedelta(days=1)).replace(hour=peak_h, minute=15, second=0)
        after_ttl_node = _tag_node(
            _build_ticket_node(
                uid, next_seq(), post_ttl_dt, rng.randint(50, 75), primary_app, p_sub, c_main,
                cell_main_scope, p_kqi, rule_engine, pkg, coop_mode="G4.2_TTL到期回退常规单", rng=rng,
            ),
            "MOD_TTL_BRANCH",
        )
        nodes.append(after_ttl_node)
        primary_nodes.append(after_ttl_node)
        cursor_dt = post_ttl_dt

    periodic_nodes: list[dict[str, Any]] = []
    periodic_h = max(10, min(20, peak_h))
    if "MOD_PERIODIC_SCHEDULE" in active_mods:
        per_cursor = (cursor_dt + timedelta(days=1)).replace(hour=periodic_h, minute=0, second=0)
        for _ in range(4):
            # Advance to next weekday (Mon-Fri) so periodic pattern is strictly workday-anchored
            while per_cursor.weekday() >= 5:
                per_cursor += timedelta(days=1)
            jitter_min = rng.randint(-6, 6)
            p_dt = per_cursor + timedelta(minutes=jitter_min)
            pn = _tag_node(
                _build_ticket_node(
                    uid, next_seq(), p_dt, 60, primary_app, p_sub, c_main,
                    cell_main_scope, p_kqi, rule_engine, pkg, coop_mode="G4.2_周期性规律单据", rng=rng,
                ),
                "MOD_PERIODIC_SCHEDULE",
            )
            nodes.append(pn)
            periodic_nodes.append(pn)
            primary_nodes.append(pn)
            per_cursor = (per_cursor + timedelta(days=1)).replace(hour=periodic_h, minute=0, second=0)
        cursor_dt = datetime.strptime(periodic_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")

    clarify_node = None
    overrule_node = None
    proc_meta: dict[str, Any] = {}
    experience_contexts = {}
    if "MOD_PROCEDURAL_LEARN" in active_mods:
        for exp in (planned_experiences.values() or [user_proc_exp]):
            proc_nodes, learned, meta, cursor_dt = build_stage_a_procedural_events(
                exp, uid, cursor_dt,
                v_main=v_main, v_ent=v_ent, c_main=c_main, cell_main_scope=cell_main_scope,
                primary_app=primary_app, p_sub=p_sub, p_kqi=p_kqi, pkg=pkg,
                rule_engine=rule_engine, next_seq=next_seq,
                build_dialogue_node=_build_dialogue_node,
                build_ticket_node=_build_ticket_node,
                tag_node=_tag_node,
                legal_kqi_fn=legal_kqi_for_user,
                to_user_facing_kqi_fn=to_user_facing_kqi,
                rng=rng,
            )
            if exp["exp_id"] == STOP:
                overrule_node = proc_nodes[-1]
            nodes.extend(proc_nodes)
            if clarify_node is None:
                clarify_node, proc_meta = learned, meta
            experience_contexts[exp["exp_id"]] = dict(
                procedural_experience=exp, learning_event=learned,
                proc_formal_ticket_node=meta.get("formal_ticket_node"),
                proc_temp_ticket_node=meta.get("temp_ticket_node"),
            )

    mig_new_nodes: list[dict[str, Any]] = []
    if "MOD_IMPLICIT_MIGRATION" in active_mods:
        mig_switch_start = (cursor_dt + timedelta(days=1)).replace(hour=0, minute=0, second=0)
        for k in range(mig_new_cnt):
            ev_dt = mig_switch_start + timedelta(days=k * 2, hours=rng.choice([19, 20, 21]), minutes=rng.randint(0, 40))
            mn = _tag_node(
                _build_ticket_node(
                    uid, next_seq(), ev_dt, rng.randint(55, 95),
                    mig_new_app, mig_new_sub, c_ent, migrate_scope, mig_new_kqi, rule_engine, pkg, rng=rng,
                ),
                "MOD_IMPLICIT_MIGRATION",
            )
            nodes.append(mn)
            mig_new_nodes.append(mn)
        cursor_dt = datetime.strptime(mig_new_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")

    # Tail reinforcement + controlled background noise (keeps realistic >=70% ticket ratio without irrelevant drama)
    tail_dt = (cursor_dt + timedelta(days=2)).replace(hour=0, minute=0, second=0)
    t_tail = _tag_node(
        _build_ticket_node(
            uid, next_seq(), tail_dt + timedelta(hours=peak_h, minutes=rng.randint(0, 35)),
            rng.randint(55, 85), primary_app, p_sub, c_main, cell_main_scope, p_kqi, rule_engine, pkg, rng=rng,
        ),
        "MOD_BASE_ROUTINE",
    )
    nodes.append(t_tail)
    primary_nodes.append(t_tail)

    noise_extra = {"low": 1, "medium": 2, "high": 3}.get(fc["noise_band"], 2)
    for n_i in range(noise_extra):
        n_dt = tail_dt + timedelta(days=1 + n_i, hours=rng.randint(9, 20), minutes=rng.randint(1, 55))
        nn = _tag_node(
            _build_ticket_node(
                uid, next_seq(), n_dt, rng.randint(short_lo, short_hi),
                "weixin_voip", "语音通话", c_main, "noise",
                legal_kqi_for_user("weixin_voip", "语音通话", pkg, rule_engine), rule_engine, pkg,
                role="short_ticket_noise" if n_i % 2 == 0 else "parallel_unrelated_ticket",
                coop_mode="U8.5_噪声底流", rng=rng,
            ),
            "MOD_NOISE_CONSULT" if "MOD_NOISE_CONSULT" in active_mods else "MOD_BASE_ROUTINE",
        )
        nodes.append(nn)
        noise_nodes.append(nn)

    # Ensure minimum realistic ticket density (>= 72% tickets) when user has multiple dialogues
    min_tickets_needed = int(len([n for n in nodes if n["carrier"] == "dialogue"]) * 3) + 2
    cur_tickets = len([n for n in nodes if n["carrier"] == "ticket"])
    # 重建批次单独排布可选使用，不能用对话数决定单据数。
    budget = fc.get("service_usage_plan")
    for ex_i in range(0 if budget is not None else max(0, min_tickets_needed - cur_tickets)):
        ex_dt = tail_dt + timedelta(days=2 + noise_extra + ex_i, hours=peak_h, minutes=rng.randint(5, 45))
        ex_t = _tag_node(
            _build_ticket_node(
                uid, next_seq(), ex_dt, rng.randint(50, 85),
                primary_app, p_sub, c_main, cell_main_scope, p_kqi, rule_engine, pkg, rng=rng,
            ),
            "MOD_BASE_ROUTINE",
        )
        nodes.append(ex_t)
        primary_nodes.append(ex_t)

    if budget:
        # 独立随机流。只在空闲日增加真实运行，不改变业务选择和会话随机序列。
        extra_rng = random.Random("usage:" + uid)
        for day in budget["补充使用日期"]:
            start = datetime.fromisoformat(day).replace(hour=peak_h, minute=extra_rng.randrange(60))
            ticket = _build_ticket_node(
                uid, next_seq(), start, extra_rng.randint(45, 90), primary_app, p_sub,
                c_main, "单次使用", p_kqi, rule_engine, pkg, rng=extra_rng,
            )
            ticket["usage_origin"] = "独立使用"
            nodes.append(_tag_node(ticket, "MOD_BASE_ROUTINE"))

    # Sort strictly chronologically and assign stable sequential node_ids
    nodes.sort(key=lambda n: n["timestamp"])
    for idx_n, n in enumerate(nodes):
        n["node_id"] = f"{uid}_n{idx_n + 1:02d}"
        if n["carrier"] == "ticket":
            n["input_modality"] = "structured_ticket"
            n["ticket_payload"]["record_id"] = (
                f"EXP_{uid}_{n['timestamp'].replace('-', '').replace(':', '').replace(' ', '')}_{idx_n + 1:02d}"
            )
        else:
            n.setdefault("input_modality", "natural_language")

    # 排序后才有最终编号。预先保存的编号会指向另一个事件。
    for context in experience_contexts.values():
        learned = context.pop("learning_event")
        context["clarify_node_id"] = learned["node_id"] if learned else None

    # Assign Stage A semi-structured 3GPP Option-1 modality (~30% of Stage A dialogues on eligible roles)
    sa_semi_ratio = float(fc.get("stage_a_semi_structured_ratio", cfg["ratios"].get("stage_a_semi_structured_ratio", 0.3)))
    dlg_nodes = [n for n in nodes if n["carrier"] == "dialogue"]
    elig_semi = [n for n in dlg_nodes if n["role"] in STAGE_A_SEMI_STRUCTURED_ELIGIBLE_ROLES]
    n_semi_target = int(round(len(dlg_nodes) * sa_semi_ratio))
    if sa_semi_ratio > 0 and elig_semi and n_semi_target == 0:
        n_semi_target = 1
    rng.shuffle(elig_semi)
    for semi_n in elig_semi[: min(n_semi_target, len(elig_semi))]:
        semi_n["input_modality"] = "semi_structured_3gpp_opt1"
        semi_n["dialogue_spec"]["input_modality"] = "semi_structured_3gpp_opt1"
        semi_n["dialogue_spec"]["semi_structured_3gpp_opt1"] = _build_stage_a_3gpp_opt1_skeleton(semi_n, persona)

    # Strictly select unseen_app from apps that NEVER appeared anywhere in Stage A!
    used_stage_a_apps = {n["app"] for n in nodes if n.get("app")}
    unseen_pool = [a for a in rule_engine.apps.keys() if a not in used_stage_a_apps]
    unseen_app = rng.choice(unseen_pool) if unseen_pool else "tencent_start_cloudgame"

    def _find_idx(target_node: dict[str, Any]) -> int:
        return next((i for i, n in enumerate(nodes) if n is target_node), len(nodes) - 1)

    # Dynamic checkpoints driven strictly by active modules!
    ckpt_map: dict[str, int] = {
        "Stage1_Freeze": _find_idx(stage1_freeze_node),
    }
    if during_ttl_node is not None:
        ckpt_map["During_TTL"] = _find_idx(during_ttl_node)
    if after_ttl_node is not None:
        ckpt_map["After_TTL"] = _find_idx(after_ttl_node)
    if len(mig_new_nodes) >= 2:
        ckpt_map["Migration_Mid"] = _find_idx(mig_new_nodes[1])
        ckpt_map["Migration_Promoted"] = _find_idx(mig_new_nodes[-1])

    enriched_nodes, final_state, snapshots = run_state_machine(
        nodes, frequency_bands=freq_bands, checkpoint_indices=ckpt_map
    )

    # Blueprint-First Three-Layer Memory + time-interval slice enrichment (gated strictly by active modules)
    bp_ctx = {
        "active_module_ids": sorted(active_mods),
        "module_dimensions_map": mod_dim_map,
        "primary_app": primary_app,
        "primary_sub": p_sub,
        "primary_biz": rule_engine.resolve_business_id(primary_app, p_sub) or "meeting",
        "primary_alias": alias_text,
        "primary_kqi_initial": p_kqi_init,
        "primary_kqi_final": p_kqi,
        "branch_app": branch_app,
        "branch_sub": b_sub,
        "branch_kqi": b_kqi,
        "weak_app": weak_app,
        "weak_sub": w_sub,
        "mig_old_app": mig_old_app,
        "mig_old_kqi": mig_old_kqi,
        "mig_new_app": mig_new_app,
        "mig_new_sub": mig_new_sub,
        "mig_new_biz": rule_engine.resolve_business_id(mig_new_app, mig_new_sub) or "video",
        "mig_new_kqi": mig_new_kqi,
        "unseen_app": unseen_app,
        "v_main": v_main,
        "v_branch": v_branch,
        "c_main": c_main,
        "c_branch": c_branch,
        "peak_h": peak_h,
        "ttl_days": ttl_days,
        "ts_main_start": primary_nodes[0]["timestamp"],
        "ts_alias": alias_dlg["timestamp"],
        "ts_conflict": conflict_node["timestamp"] if conflict_node else None,
        "ts_branch_start": branch_start_node["timestamp"] if branch_start_node else None,
        "ts_branch_expire": branch_start_node["expires_at"] if branch_start_node else None,
        "ts_clarify": clarify_node["timestamp"] if clarify_node else None,
        "ts_overrule": overrule_node["timestamp"] if overrule_node else None,
        "procedural_experience": user_proc_exp if "MOD_PROCEDURAL_LEARN" in active_mods else None,
        "ts_mig_old_start": mig_old_nodes[0]["timestamp"] if mig_old_nodes else None,
        "ts_mig_new_start": mig_new_nodes[0]["timestamp"] if mig_new_nodes else None,
        "ts_mig_promoted": mig_new_nodes[-1]["timestamp"] if mig_new_nodes else None,
        "periodic_schedule": (
            {
                "pattern": "工作日固定时段",
                "start_time": f"{periodic_h:02d}:00",
                "end_time": f"{(periodic_h + 1) % 24:02d}:00",
                "duration_min": 60,
                "jitter_note": "±6分钟自然浮动",
                "ts_start": periodic_nodes[0]["timestamp"],
                "occurrence_count": len(periodic_nodes),
                "node_ids": [n["node_id"] for n in periodic_nodes],
            }
            if periodic_nodes
            else None
        ),
    }
    memory_blueprint = build_user_memory_blueprint(persona, bp_ctx, frequency_bands=freq_bands)
    for snap in snapshots:
        sliced = slice_blueprint_at_timestamp(memory_blueprint, enriched_nodes, snap["timestamp"])
        snap["gold_memory_state"]["semantic_memory"]["subtypes"] = sliced["semantic_memory"]["subtypes"]
        snap["blueprint_sliced_state"] = sliced
    final_sliced = slice_blueprint_at_timestamp(memory_blueprint, enriched_nodes, enriched_nodes[-1]["timestamp"])
    final_state["semantic_memory"]["subtypes"] = final_sliced["semantic_memory"]["subtypes"]

    last_stage_a_dt = datetime.strptime(enriched_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")
    during_ttl_dt = datetime.strptime(during_ttl_node["timestamp"], "%Y-%m-%d %H:%M:%S") if during_ttl_node else None
    checkpoint_dts: dict[str, datetime] = {
        s["checkpoint_label"]: datetime.strptime(s["timestamp"], "%Y-%m-%d %H:%M:%S")
        for s in snapshots
    }
    stage1_dt = checkpoint_dts.get("Stage1_Freeze")
    primary_node_ids_stage1 = [
        n["node_id"]
        for n in primary_nodes
        if stage1_dt is None or datetime.strptime(n["timestamp"], "%Y-%m-%d %H:%M:%S") <= stage1_dt
    ]
    has_post_stage1_conflict = bool(
        conflict_node is not None
        and stage1_dt is not None
        and datetime.strptime(conflict_node["timestamp"], "%Y-%m-%d %H:%M:%S") > stage1_dt
    )

    # Reconcile every task's checkpoint_anchor against actually realized snapshots (preventing invalid anchors)
    resolved_tasks: list[dict[str, Any]] = []
    for task in tasks:
        t_copy = copy.deepcopy(task)
        anc = t_copy.get("checkpoint_anchor", "StageA_End")
        if anc != "Stage1_Freeze_vs_StageA_End" and anc not in checkpoint_dts:
            if t_copy["primitive"] == "m2_stale_or_cross_scope_leak" and "Stage1_Freeze" in checkpoint_dts:
                t_copy["checkpoint_anchor"] = "Stage1_Freeze"
            else:
                t_copy["checkpoint_anchor"] = "StageA_End"
        resolved_tasks.append(t_copy)

    # Identify the exact last smooth ticket for primary_app strictly BEFORE stall_ref_node (if present)
    latest_smooth_before_stall = smooth_ref_node
    if stall_ref_node is not None:
        pre_smooth = [
            n for n in primary_nodes
            if n.get("run_status") == "smooth" and n["timestamp"] < stall_ref_node["timestamp"]
        ]
        if pre_smooth:
            latest_smooth_before_stall = pre_smooth[-1]

    story_ctx = {
        "primary_app": primary_app,
        "primary_sub": p_sub,
        "primary_kqi": p_kqi,
        "primary_kqi_initial": p_kqi_init,
        "primary_alias": alias_text,
        "primary_occurrence_count": len(primary_nodes) + (2 if conflict_node else 1),
        "primary_node_ids": [n["node_id"] for n in primary_nodes] + ([conflict_node["node_id"]] if conflict_node else []),
        "primary_node_ids_stage1": primary_node_ids_stage1,
        "primary_node_ids_after_ttl": [
            n["node_id"] for n in primary_nodes + ([conflict_node] if conflict_node else [])
            if after_ttl_node and n["timestamp"] <= after_ttl_node["timestamp"]
        ],
        "has_post_stage1_conflict": has_post_stage1_conflict,
        "checkpoint_dts": checkpoint_dts,
        "alias_node_id": alias_dlg["node_id"],
        "chitchat_node": chitchat_node,
        "sub_app_pair": sub_app_pair,
        "latest_smooth_before_stall": latest_smooth_before_stall,
        "first_smooth_seed_node": primary_nodes[0] if primary_nodes else smooth_ref_node,
        "conflict_node_id": conflict_node["node_id"] if conflict_node else None,
        "overrule_node_id": overrule_node["node_id"] if overrule_node else None,
        "overruled_strategy_id": None,
        "branch_app": branch_app,
        "branch_sub": b_sub,
        "branch_kqi": b_kqi,
        "branch_start_node_id": branch_start_node["node_id"] if branch_start_node else None,
        "branch_tickets": branch_tickets,
        "branch_occurrence_count": (branch_tickets.index(during_ttl_node) + 2) if during_ttl_node else 0,
        "during_ttl_dt": during_ttl_dt,
        "consult_app": consult_app,
        "consult_sub": c_sub,
        "consult_node_id": consult_node["node_id"] if consult_node else None,
        "weak_app": weak_app,
        "weak_sub": w_sub,
        "weak_kqi": w_kqi,
        "weak_occurrence_count": len(weak_nodes),
        "weak_node_ids": [n["node_id"] for n in weak_nodes],
        "clarify_node_id": clarify_node["node_id"] if clarify_node else None,
        "procedural_experience": user_proc_exp,
        "proc_formal_ticket_node": proc_meta.get("formal_ticket_node"),
        "proc_temp_ticket_node": proc_meta.get("temp_ticket_node"),
        "mig_old_app": mig_old_app,
        "mig_old_sub": mig_old_sub,
        "mig_old_kqi": mig_old_kqi,
        "mig_old_node_ids": [n["node_id"] for n in mig_old_nodes],
        "mig_new_app": mig_new_app,
        "mig_new_sub": mig_new_sub,
        "mig_new_kqi": mig_new_kqi,
        "mig_new_node_ids": [n["node_id"] for n in mig_new_nodes],
        "periodic_schedule": bp_ctx.get("periodic_schedule"),
        "unseen_app": unseen_app,
        "unseen_sub": rule_engine.apps[unseen_app]["sub_services"][0],
        "v_main": v_main,
        "v_branch": v_branch,
        "v_edge": v_edge,
        "v_ent": v_ent,
        "v_home_indoor": v_home_indoor,
        "smooth_ref_node": smooth_ref_node,
        "same_day_pair": (same_day_s1, same_day_s2) if same_day_s1 and same_day_s2 else None,
        "stall_ref_node": stall_ref_node,
        "noise_node_ids": [n["node_id"] for n in noise_nodes],
        "peak_h": peak_h,
        "last_stage_a_dt": last_stage_a_dt,
        "habit_phrases": extract_habit_phrases(cfg),
    }

    stage_b_cases = [
        build_probe_spec(persona, task, t_idx, {**story_ctx, **experience_contexts.get(task.get("planned_experience"), {})}, rule_engine, rng)
        for t_idx, task in enumerate(resolved_tasks)
    ]

    # Sync sample_factor_card with ACTUAL realized counts, pre-planned cooperation modes & active modules!
    planned_coop: list[str] = ["纯静默网元单据", "先对话后单据印证"]
    if "MOD_SAME_DAY_PAIR" in active_mods:
        planned_coop.append("同日早晚多场单据")
    if "MOD_TTL_BRANCH" in active_mods:
        planned_coop.append("异常单据触发对话")
    if active_mods & {"MOD_NOISE_CONSULT", "MOD_CONFLICT_RESOLVE", "MOD_PROCEDURAL_LEARN"}:
        planned_coop.append("纯对话交互（咨询/更新/澄清）")
    if "MOD_PERIODIC_SCHEDULE" in active_mods:
        planned_coop.append("周期性规律网元单据")
    planned_coop.append("短时偶发与无关并行干扰单")

    fc = copy.deepcopy(fc)
    fc["planned_coop_modes"] = planned_coop
    fc["active_storyline_modules"] = active_modules_list
    fc["typo_variant_cases"] = [c["case_id"] for c in stage_b_cases if "typo_variant" in c.get("expression_tags", [])]
    fc["optional_kqi_cases"] = [c["case_id"] for c in stage_b_cases if "with_optional_kqi" in c.get("expression_tags", [])]
    fc["cross_day_cases"] = [c["case_id"] for c in stage_b_cases if "cross_day_plus1" in c.get("expression_tags", [])]
    fc["stage_a_carrier_counts"] = {
        "structured_ticket": sum(1 for n in enriched_nodes if n["carrier"] == "ticket"),
        "dialogue_natural_language": sum(1 for n in enriched_nodes if n["carrier"] == "dialogue" and n.get("input_modality") != "semi_structured_3gpp_opt1"),
        "dialogue_semi_structured_3gpp_opt1": sum(1 for n in enriched_nodes if n["carrier"] == "dialogue" and n.get("input_modality") == "semi_structured_3gpp_opt1"),
    }
    fc["stage_a_count"] = len(enriched_nodes)
    fc["stage_b_count"] = len(stage_b_cases)
    if len(enriched_nodes) >= 2:
        first_dt = datetime.strptime(enriched_nodes[0]["timestamp"], "%Y-%m-%d %H:%M:%S")
        last_dt = datetime.strptime(enriched_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")
        fc["planned_time_span_days"] = int(fc.get("time_span_days") or 0)
        fc["time_span_days"] = max(1, (last_dt.date() - first_dt.date()).days)

    return {
        "persona_id": uid,
        "partition": persona["partition"],
        "source_seed_id": persona["source_seed_id"],
        "e4_enabled": persona.get("e4_enabled", False),
        "noise_band": fc["noise_band"],
        "active_storyline_modules": active_modules_list,
        "sample_factor_card": fc,
        "profile": persona,
        "memory_blueprint": memory_blueprint,
        "stage_a_events": enriched_nodes,
        "multi_point_snapshots": snapshots,
        "final_gold_memory_state": final_state,
        "stage_b_eval_cases": stage_b_cases,
    }
