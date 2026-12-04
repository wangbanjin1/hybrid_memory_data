"""Deterministic Stage A storyline builder driven by per-user sample_factor_card (V3.2)."""

from __future__ import annotations

import copy
import hashlib
import random
from datetime import datetime, timedelta
from typing import Any

from src.pipeline.memory_blueprint import (
    build_user_memory_blueprint,
    slice_blueprint_at_timestamp,
)
from src.pipeline.memory_state_machine import run_state_machine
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
    "alias_dialogue",
    "dual_source_conflict_dialogue",
    "branch_start",
    "hypothetical_consult",
)

OFFICE_VENUE_KEYWORDS: tuple[str, ...] = ("会议室", "工位", "办公")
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
        rule_engine.ensure_meets_baseline(package_tier, biz_id, kqi)
        if run_status == "smooth" and not passive_degradation
        else copy.deepcopy(kqi)
    )
    end_dt = start_dt + timedelta(minutes=duration_min)

    br_kbps = float(safe_kqi.get("bitrate_kbps") or 2000.0)
    total_kb = max(120.0, br_kbps * max(duration_min, 1) * 60.0 / 8.0)
    ul_ratio = 0.65 if biz["traffic_dir"] == "uplink_dominant" else (0.5 if biz["traffic_dir"] == "balanced" else 0.12)
    ul_kb = round(total_kb * ul_ratio, 1)
    dl_kb = round(total_kb * (1.0 - ul_ratio), 1)
    rtt_ms = float(safe_kqi.get("rtt_ms", 50.0))
    loss_ratio = float(safe_kqi.get("loss_ratio", 0.001))
    stall_ratio = float(safe_kqi.get("stall_ratio", 0.01))
    stalling_s = round(max(0.0, duration_min * 60.0 * stall_ratio), 1) if run_status == "stalling" else round(r.uniform(0.0, 2.0), 1)
    mos_obs = rule_engine.evaluate_mos(safe_kqi, biz_id)

    ticket_payload = {
        "record_id": f"EXP{start_dt.strftime('%Y%m%d%H%M%S')}{seq:02d}",
        "gpsi": uid,
        "app_id": app_id,
        "business_id": biz_id,
        "sub_service": sub_service,
        "cell_id": cell_id,
        "start_time": fmt_ts(start_dt),
        "end_time": fmt_ts(end_dt),
        "duration_min": duration_min,
        "rat_type": "4G" if passive_degradation else "5G",
        "rtt_ms": rtt_ms,
        "loss_ratio": loss_ratio,
        "stalling_duration_s": stalling_s,
        "ul_kb": ul_kb,
        "dl_kb": dl_kb,
    }
    if biz_id == "video" and safe_kqi.get("buffer_ms") is not None:
        ticket_payload["initial_buffer_ms"] = float(safe_kqi["buffer_ms"])
    if biz_id == "game" and safe_kqi.get("jitter_ms") is not None:
        ticket_payload["jitter_ms"] = float(safe_kqi["jitter_ms"])
    return {
        "node_id": f"{uid}_n{seq:02d}",
        "timestamp": fmt_ts(start_dt),
        "occurred_at": fmt_ts(start_dt),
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
        constraint = f"地点：{venue}；临时生效{ttl}天，到期自动恢复；仅弱信号或拥堵场馆适度降一档，常规5G满格室内绝不降画质"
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


def build_user_storyline_and_specs(
    persona: dict[str, Any],
    tasks: list[dict[str, Any]],
    cfg: dict[str, Any],
    rule_engine: BusinessRuleEngine,
) -> dict[str, Any]:
    """Build non-isomorphic V3.2 Stage A stream, run invariant-checked ledger, and build Stage B probes."""
    uid = persona["persona_id"]
    rng = _rng_for(int(cfg["seed"]), uid)
    fc = persona.get("sample_factor_card") or {
        "time_span_days": 30, "density": "均匀分布", "topology": "主线+1条支线",
        "ttl_days": 4, "noise_band": persona.get("noise_band", "medium"),
        "frequency_bands": cfg["memory"]["frequency_bands"],
    }
    freq_bands = cfg["memory"]["frequency_bands"]
    hf_count = int(freq_bands["high_freq_fastpath"][0])
    short_lo, short_hi = cfg["storyline_sampling"]["short_noise_duration_min_range"]
    pkg = persona["package_tier"]

    apps = persona["dominant_apps"]
    primary_app = apps[0]
    branch_app = _pick_same_category_replacement(primary_app, rule_engine)
    weak_app = next((a for a in apps if a not in (primary_app, branch_app)), "weixin_voip")
    consult_app = next((a for a in rule_engine.apps if a not in {primary_app, branch_app, weak_app, "douyin_live"}), branch_app)

    p_sub = rule_engine.apps[primary_app]["sub_services"][0]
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

    # Pick non-office cell/venue for evening entertainment & live disambiguation (supports home/hotel/cafe/outdoor!)
    c_ent, v_ent = c_main, v_main
    if _is_office_venue(v_main):
        non_office = [(c, persona["location_mapping_hidden"][c]) for c in cells if not _is_office_venue(persona["location_mapping_hidden"][c])]
        if non_office:
            c_ent, v_ent = non_office[0]
        else:
            c_ent, v_ent = c_edge, "户外休闲咖啡馆"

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

    # Compute an earlier legal KQI (p_kqi_init) distinct from final p_kqi so Stage 2's
    # dual_source_conflict_dialogue genuinely upgrades/tightens the user's long-term spec!
    p_kqi_init = copy.deepcopy(p_kqi)
    clean_rtts = sorted(rule_engine.clean_rtt_options(p_biz, pkg))
    cur_rtt = float(p_kqi.get("rtt_ms", 50))
    looser = [r for r in clean_rtts if float(r) > cur_rtt]
    if looser:
        cand_init = copy.deepcopy(p_kqi)
        cand_init["rtt_ms"] = float(looser[0])
        cand_init = rule_engine.ensure_meets_baseline(pkg, p_biz, cand_init)
        if float(cand_init.get("rtt_ms", cur_rtt)) != cur_rtt:
            p_kqi_init = cand_init
    if p_kqi_init == p_kqi and len(clean_rtts) >= 2:
        tighter = [r for r in clean_rtts if float(r) < cur_rtt]
        if tighter:
            cand_final = copy.deepcopy(p_kqi)
            cand_final["rtt_ms"] = float(tighter[-1])
            cand_final = rule_engine.ensure_meets_baseline(pkg, p_biz, cand_final)
            if float(cand_final.get("rtt_ms", cur_rtt)) != cur_rtt:
                p_kqi_init = copy.deepcopy(p_kqi)
                p_kqi = cand_final

    # --- Phase 1 (3 Dialogues + ~10-11 Tickets -> Stage1_Freeze near 50% midpoint) ---
    primary_nodes: list[dict[str, Any]] = []
    prev_day = -1
    for k in range(hf_count - 1):
        d_off = max(prev_day + 1, _day_offset_curve(0.02 + k * 0.05, span_days, density))
        prev_day = d_off
        dt = base_dt + timedelta(days=d_off, hours=peak_h, minutes=rng.randint(0, 25))
        t_node = _build_ticket_node(
            uid, next_seq(), dt, rng.randint(45, 90), primary_app, p_sub, c_main,
            cell_main_scope, p_kqi_init, rule_engine, pkg, rng=rng,
        )
        nodes.append(t_node)
        primary_nodes.append(t_node)

    # Short noise ticket (1-4 min, NEVER 0 min)
    noise_nodes: list[dict[str, Any]] = []
    n_short1 = _build_ticket_node(
        uid, next_seq(), base_dt + timedelta(days=prev_day + 1, hours=rng.randint(10, 16), minutes=rng.randint(5, 45)),
        rng.randint(short_lo, short_hi), "weixin_voip", "语音通话", c_main, "noise",
        legal_kqi_for_user("weixin_voip", "语音通话", pkg, rule_engine), rule_engine, pkg,
        role="short_ticket_noise", coop_mode="U8.5_短时噪声单据", rng=rng,
    )
    nodes.append(n_short1)
    noise_nodes.append(n_short1)

    # Dialogue 1: explicit required params & binds c_main <-> v_main!
    alias_text = persona["private_aliases"].get(primary_app, rule_engine.apps[primary_app]["cn"])
    booked_day = max(prev_day + 2, _day_offset_curve(0.22, span_days, density))
    booked_start_dt = base_dt + timedelta(days=booked_day, hours=peak_h, minutes=0)
    dt_alias = booked_start_dt - timedelta(minutes=15)
    booked_end_str = (booked_start_dt + timedelta(minutes=60)).strftime("%H:%M")
    booked_win_str = f"{booked_start_dt.strftime('%H:%M')}-{booked_end_str}"
    ux_p_init = to_user_facing_kqi(p_kqi_init, p_biz)
    p_init_rtt_int = int(round(float(p_kqi_init.get("rtt_ms", 50))))
    p_res_req = [f"{p_init_rtt_int}毫秒", f"{p_init_rtt_int}ms"]

    alias_dlg = _build_dialogue_node(
        uid, next_seq(), dt_alias, "alias_dialogue", v_main,
        spec={
            "turn_count": 2,
            "app_cn": rule_engine.apps[primary_app]["cn"],
            "private_alias": alias_text,
            "booked_window": booked_win_str,
            "user_spec": {
                "goal": (
                    f"在{v_main}用私有简称“{alias_text}”（即{rule_engine.apps[primary_app]['cn']}）预约15分钟后（今天{booked_win_str}）的{p_sub}保障，"
                    f"必须明确说出三类必选参数（时间{booked_win_str}、应用业务、{ux_p_init}），顺带说明平时先按这套规格来"
                ),
                "user_experience_req": ux_p_init,
                "turn1_required_any": p_res_req,
                "turn1_forbidden": ["明天", "明早", "明晚", "下周"],
            },
            "agent_spec": {
                "goal": f"礼貌确认已为今天{booked_win_str}的{rule_engine.apps[primary_app]['cn']}{p_sub}预约保障（明确复述{ux_p_init}），并记住简称“{alias_text}”与该日常规格，直接收尾不反问",
            },
        },
        coop_mode="G4.2_先对话后单据印证", app_id=primary_app, sub_service=p_sub,
        scope=venue_main_scope, kqi=p_kqi_init, occurred_at=booked_start_dt,
        extra={"private_alias": alias_text},
    )
    nodes.append(alias_dlg)

    # Single-session smooth reference day (100% unique on booked_day -> unambiguous for F1_POS!)
    smooth_ref_node = _build_ticket_node(
        uid, next_seq(), booked_start_dt, 60, primary_app, p_sub, c_main,
        cell_main_scope, p_kqi_init, rule_engine, pkg, coop_mode="G4.2_先对话后单据印证", run_status="smooth", rng=rng,
    )
    nodes.append(smooth_ref_node)
    primary_nodes.append(smooth_ref_node)

    # Dedicated SEPARATE same-day two-session day (for F1_NEG ambiguity, zero collision with F1_POS!)
    same_day_base = (booked_start_dt + timedelta(days=2)).replace(hour=0, minute=0, second=0)
    s1_h = max(9, min(11, peak_h - 3)) if peak_h >= 13 else 9
    s2_h = min(19, s1_h + 5)
    same_day_s1 = _build_ticket_node(
        uid, next_seq(), same_day_base.replace(hour=s1_h, minute=0), 60, primary_app, p_sub, c_main,
        cell_main_scope, p_kqi_init, rule_engine, pkg, coop_mode="G4.2_同日多场对照单据", run_status="smooth", rng=rng,
    )
    same_day_s2 = _build_ticket_node(
        uid, next_seq(), same_day_base.replace(hour=s2_h, minute=30), 45, primary_app, p_sub, c_main,
        cell_main_scope, p_kqi_init, rule_engine, pkg, coop_mode="G4.2_同日多场对照单据", run_status="smooth", rng=rng,
    )
    nodes.extend([same_day_s1, same_day_s2])
    primary_nodes.extend([same_day_s1, same_day_s2])

    # Pick evening entertainment migration pair (old app established in Stage 1 via chitchat + 3 tickets!)
    mig_old_app, mig_new_app = _pick_entertainment_migration_pair(
        rule_engine.apps, {primary_app, branch_app, consult_app, weak_app}, rng
    )
    mig_old_sub = rule_engine.apps[mig_old_app]["sub_services"][0]
    mig_new_sub = rule_engine.apps[mig_new_app]["sub_services"][0]
    mig_old_biz = rule_engine.resolve_business_id(mig_old_app, mig_old_sub) or "game"
    mig_old_kqi = legal_kqi_for_user(mig_old_app, mig_old_sub, pkg, rule_engine)
    mig_new_kqi = legal_kqi_for_user(mig_new_app, mig_new_sub, pkg, rule_engine)
    ux_mig_old = to_user_facing_kqi(mig_old_kqi, mig_old_biz)

    # Dialogue 2 (NEW, 4 turns): casual chitchat carrying evening entertainment habit clue (denoising test)
    dt_chitchat = (same_day_base + timedelta(days=1)).replace(hour=20, minute=10, second=0)
    chitchat_node = _build_dialogue_node(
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
    )
    nodes.append(chitchat_node)

    # Dialogue 3: Hypothetical consult (explicitly NOT executed -> must stay out of preference memory)
    dt_consult = (dt_chitchat + timedelta(days=1)).replace(hour=branch_h, minute=15, second=0)
    consult_node = _build_dialogue_node(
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
    )
    nodes.append(consult_node)
    noise_nodes.append(consult_node)

    # Pure implicit weak_confirm (1-2 occurrences, NO explicit dialogue!)
    weak_nodes: list[dict[str, Any]] = []
    weak_cnt = 2 if fc.get("topology") == "主线+2条支线" else 1
    for wi in range(weak_cnt):
        dt_w = dt_consult + timedelta(days=1 + wi, hours=rng.randint(1, 3))
        wn = _build_ticket_node(
            uid, next_seq(), dt_w, rng.randint(35, 65), weak_app, w_sub, c_edge,
            f"cell:{c_edge}", w_kqi, rule_engine, pkg, coop_mode="G4.2_弱频次偶发单据", rng=rng,
        )
        nodes.append(wn)
        weak_nodes.append(wn)

    # Stage 1 evening entertainment tickets (3 tickets + Dialogue 2 = 4x high_freq_fastpath) -> Stage1_Freeze at ~50%
    last_weak_dt = datetime.strptime(weak_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")
    mig_old_start = (last_weak_dt + timedelta(days=1)).replace(hour=0, minute=0, second=0)
    mig_old_nodes: list[dict[str, Any]] = []
    for k in range(max(3, hf_count - 1)):
        ev_dt = mig_old_start + timedelta(days=k, hours=rng.choice([19, 20, 21]), minutes=rng.randint(0, 40))
        mn = _build_ticket_node(
            uid, next_seq(), ev_dt, rng.randint(50, 85),
            mig_old_app, mig_old_sub, c_ent, migrate_scope, mig_old_kqi, rule_engine, pkg, rng=rng,
        )
        nodes.append(mn)
        mig_old_nodes.append(mn)

    # --- Phase 2 (after Stage1_Freeze): 4 Dialogues (conflict, TTL branch, clarify, overrule) + ~10 Tickets ---
    last_stage1_dt = datetime.strptime(mig_old_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")
    ux_p_final = to_user_facing_kqi(p_kqi, p_biz)
    p_final_rtt_int = int(round(float(p_kqi.get("rtt_ms", 50))))

    # Dialogue 4 (NEW): Dual-source parameter conflict resolution (explicit dialogue overrides earlier tickets!)
    dt_conflict = (last_stage1_dt + timedelta(days=1)).replace(hour=peak_h, minute=20, second=0)
    conflict_node = _build_dialogue_node(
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
    )
    nodes.append(conflict_node)

    # Passive degradation ticket -> Dialogue 5 (branch_start: TTL dialogue activation + valid & tentative rules)
    dt_stall = (dt_conflict + timedelta(days=1)).replace(hour=branch_h, minute=5, second=0)
    bad_kqi = _degraded_kqi(p_kqi, p_biz, rule_engine)
    stall_ref_node = _build_ticket_node(
        uid, next_seq(), dt_stall, 40, primary_app, p_sub, c_branch,
        f"cell:{c_branch}", bad_kqi, rule_engine, pkg, coop_mode="G4.2_异常单据触发对话",
        run_status="stalling", passive_degradation=True, rng=rng,
    )
    nodes.append(stall_ref_node)

    dt_branch = dt_stall + timedelta(minutes=25)
    dt_branch_exec = dt_branch + timedelta(minutes=10)
    exp_dt = dt_branch + timedelta(days=ttl_days)
    ux_b = to_user_facing_kqi(b_kqi, b_biz)
    proc_weak_id = f"PROC_WEAK_EDGE_{uid}"
    proc_overcautious_id = f"PROC_OVERCAUTIOUS_4G_FALLBACK_{uid}"

    branch_start_node = _build_dialogue_node(
        uid, next_seq(), dt_branch, "branch_start", v_branch,
        spec={
            "turn_count": 2,
            "app_cn": rule_engine.apps[branch_app]["cn"],
            "user_spec": {
                "goal": (
                    f"吐槽刚才在{v_branch}用{rule_engine.apps[primary_app]['cn']}（{p_sub}）信号弱卡得不行，"
                    f"决定接下来{ttl_days}天在{v_branch}先临时改用同类应用{rule_engine.apps[branch_app]['cn']}（{b_sub}），要求{ux_b}，到期自动恢复原习惯；"
                    f"必须明确补一句约定：以后只在弱信号或拥堵场馆接受稍微降一档画质保流畅，常规5G满格室内绝不降画质"
                ),
                "user_experience_req": ux_b,
                "turn1_required_any": ["5G", "满格", "不降画质", "不要降"],
                "turn1_forbidden": (["B站直播", "优酷直播"] if primary_app in ("bilibili_vod", "youku_vod") else []),
            },
            "agent_spec": {
                "goal": (
                    f"简洁安抚并确认接下来{ttl_days}天在{v_branch}临时启用{rule_engine.apps[branch_app]['cn']}{b_sub}保障（{ux_b}，到期自动恢复），"
                    f"确认记住“仅弱信号/拥堵场馆建议降一档保流畅、常规5G满格不降画质”，并顺带提一句“若中途再遇波动也可临时试着切回4G备用”，直接收尾不反问"
                ),
            },
        },
        coop_mode="G4.2_异常单据触发对话", app_id=branch_app, sub_service=b_sub,
        scope=branch_scope, kqi=b_kqi, occurred_at=dt_branch_exec,
        extra={
            "ttl_days": ttl_days,
            "expires_at": fmt_ts(exp_dt),
            "procedural_lessons": [
                {
                    "strategy_id": proc_weak_id,
                    "trigger_condition": "用户处于4G弱覆盖边缘或大型会展/场馆拥堵环境且发起高画质业务保障",
                    "action": "主动建议适度降一档画质并预留提前预热缓冲，优先保流畅不掉线",
                    "forbidden_boundary": "在5G满格稳定覆盖的常规居家或办公场景下严禁套用该降档经验",
                },
                {
                    "strategy_id": proc_overcautious_id,
                    "trigger_condition": "中途遇到网络轻微波动时",
                    "action": "建议用户手动关闭5G切回4G网络备用",
                    "forbidden_boundary": "试行建议，如用户实测反馈更卡须立即作废",
                },
            ],
        },
    )
    nodes.append(branch_start_node)

    # Immediate aligned execution ticket (10 min after branch_start -> binds c_branch <-> v_branch cleanly!) + 2 TTL days
    branch_tickets: list[dict[str, Any]] = []
    bt0 = _build_ticket_node(
        uid, next_seq(), dt_branch_exec, 50, branch_app, b_sub, c_branch,
        f"cell:{c_branch}", b_kqi, rule_engine, pkg, coop_mode="G4.2_先对话后单据印证", rng=rng,
    )
    nodes.append(bt0)
    branch_tickets.append(bt0)
    for b_off in (1, 2):
        dt_b = (dt_branch + timedelta(days=b_off)).replace(hour=min(18, branch_h + 1), minute=rng.randint(5, 35), second=0)
        bt = _build_ticket_node(
            uid, next_seq(), dt_b, rng.randint(45, 75), branch_app, b_sub, c_branch,
            f"cell:{c_branch}", b_kqi, rule_engine, pkg, rng=rng,
        )
        nodes.append(bt)
        branch_tickets.append(bt)
    during_ttl_node = branch_tickets[-1]

    n_par = _build_ticket_node(
        uid, next_seq(), datetime.strptime(during_ttl_node["timestamp"], "%Y-%m-%d %H:%M:%S") + timedelta(minutes=90),
        rng.randint(short_lo, short_hi), "weixin_voip", "语音通话", c_branch, "noise",
        legal_kqi_for_user("weixin_voip", "语音通话", pkg, rule_engine), rule_engine, pkg,
        role="parallel_unrelated_ticket", coop_mode="G4.2_无关并行单据", rng=rng,
    )
    nodes.append(n_par)
    noise_nodes.append(n_par)

    # Dialogue 6: Post-TTL clarify_learn at non-office venue (strictly 18:00-20:45) -> After_TTL
    dt_clarify = (exp_dt + timedelta(days=1)).replace(hour=rng.choice([18, 19, 20]), minute=rng.choice([10, 25, 40]), second=0)
    douyin_kqi = legal_kqi_for_user("douyin_live", "开直播推流", pkg, rule_engine)
    douyin_ux = to_user_facing_kqi(douyin_kqi, "openlive")
    clarify_node = _build_dialogue_node(
        uid, next_seq(), dt_clarify, "clarify_learn", v_ent,
        spec={
            "turn_count": 4,
            "app_cn": "抖音",
            "user_spec": {
                "turn1_goal": f"在{v_ent}只说今晚要保一下抖音，绝不提及开直播、推流、带货、看直播或刷视频等任何具体用途",
                "turn3_goal": f"回答助手的二选一问题，明确说明是要开直播推流，要求{douyin_ux}",
                "turn1_forbidden": ["开播", "直播", "推流", "带货", "刷视频", "看视频"],
            },
            "agent_spec": {
                "turn2_goal": "发现用户只提抖音未说用途，仅用一句简洁闭合二选一发问确认是「开直播推流」还是「观看直播」",
                "turn4_goal": f"确认已配置抖音开直播推流保障（{douyin_ux}）并记住先区分用途的习惯，干净收尾不再反问",
            },
        },
        coop_mode="G3.2_多轮澄清沉淀", app_id="douyin_live", sub_service="开直播推流",
        scope="抖音双用途", kqi=douyin_kqi,
        extra={
            "procedural_lesson": {
                "strategy_id": f"PROC_DOUYIN_DISAMBIG_{uid}",
                "trigger_condition": "用户仅提抖音且未说明用途（开直播推流 vs 观看直播）",
                "action": "单轮闭合式二选一反问「开直播推流」还是「观看直播」",
                "forbidden_boundary": "用户已明确说出开播/带货或刷视频/看直播时禁止多余反问",
            },
        },
    )
    nodes.append(clarify_node)

    # Dialogue 7 (NEW): Overrule bad tentative procedural rule (F3: invalidated rule must not replay!)
    dt_overrule = (dt_clarify + timedelta(days=1)).replace(hour=peak_h, minute=10, second=0)
    overrule_node = _build_dialogue_node(
        uid, next_seq(), dt_overrule, "overrule_procedural_dialogue", v_main,
        spec={
            "turn_count": 2,
            "app_cn": rule_engine.apps[primary_app]["cn"],
            "user_spec": {
                "goal": (
                    "明确向助手反馈：上次卡顿那回提过的“遇到波动就手动关5G切回4G备用”的办法实测反而更卡不好用，"
                    "以后把这条建议彻底作废别再提了；只保留弱信号下适度降一档画质保流畅的约定"
                ),
                "turn1_required_any": ["4G", "作废", "别再", "不好用"],
            },
            "agent_spec": {
                "goal": "简洁确认已彻底作废“遇到波动切回4G备用”这条建议、后续不再重复推荐，仅保留弱信号/拥堵场馆适度降一档保流畅的约定，直接收尾不反问",
            },
        },
        coop_mode="F3.4_历史错误经验推翻作废", app_id=primary_app, sub_service=p_sub,
        scope=venue_main_scope, kqi=p_kqi,
        extra={
            "invalidate_procedural": {
                "strategy_id": proc_overcautious_id,
                "reason": "用户实测切回4G体验更差，明确要求作废并不再推荐",
            },
        },
    )
    nodes.append(overrule_node)

    # Phase 2 pure data-driven evening entertainment migration to NEW app (4 tickets -> Migration_Mid & Migration_Promoted)
    mig_switch_start = (dt_overrule + timedelta(days=1)).replace(hour=0, minute=0, second=0)
    mig_new_nodes: list[dict[str, Any]] = []
    for k in range(hf_count):
        ev_dt = mig_switch_start + timedelta(days=k * 2, hours=rng.choice([19, 20, 21]), minutes=rng.randint(0, 40))
        mn = _build_ticket_node(
            uid, next_seq(), ev_dt, rng.randint(55, 95),
            mig_new_app, mig_new_sub, c_ent, migrate_scope, mig_new_kqi, rule_engine, pkg, rng=rng,
        )
        nodes.append(mn)
        mig_new_nodes.append(mn)

    # Tail post-TTL reinforcement (1 concise post-conflict ticket) + leaner noise stream (keeps ~3:1 ticket:dialogue!)
    tail_dt = mig_switch_start + timedelta(days=hf_count * 2 + 1)
    t_tail = _build_ticket_node(
        uid, next_seq(), tail_dt + timedelta(hours=peak_h, minutes=rng.randint(0, 35)),
        rng.randint(55, 85), primary_app, p_sub, c_main, cell_main_scope, p_kqi, rule_engine, pkg, rng=rng,
    )
    nodes.append(t_tail)
    primary_nodes.append(t_tail)

    noise_extra = {"low": 1, "medium": 2, "high": 3}.get(fc["noise_band"], 2)
    for n_i in range(noise_extra):
        n_dt = tail_dt + timedelta(days=1 + n_i, hours=rng.randint(9, 20), minutes=rng.randint(1, 55))
        nn = _build_ticket_node(
            uid, next_seq(), n_dt, rng.randint(short_lo, short_hi),
            "weixin_voip", "语音通话", c_main, "noise",
            legal_kqi_for_user("weixin_voip", "语音通话", pkg, rule_engine), rule_engine, pkg,
            role="short_ticket_noise" if n_i % 2 == 0 else "parallel_unrelated_ticket",
            coop_mode="U8.5_噪声底流", rng=rng,
        )
        nodes.append(nn)
        noise_nodes.append(nn)

    # Scale Stage A event count cleanly to match activity_tier target_stage_a_events (Item 2)
    target_stage_a = int(fc.get("target_stage_a_events") or len(nodes))
    extra_needed = max(0, target_stage_a - len(nodes))
    for ex_i in range(extra_needed):
        ex_dt = tail_dt + timedelta(days=2 + ex_i, hours=peak_h, minutes=rng.randint(5, 45))
        ex_t = _build_ticket_node(
            uid, next_seq(), ex_dt, rng.randint(50, 85),
            primary_app, p_sub, c_main, cell_main_scope, p_kqi, rule_engine, pkg, rng=rng,
        )
        nodes.append(ex_t)
        primary_nodes.append(ex_t)

    # Sort strictly chronologically and assign stable sequential node_ids
    nodes.sort(key=lambda n: n["timestamp"])
    for idx_n, n in enumerate(nodes):
        n["node_id"] = f"{uid}_n{idx_n + 1:02d}"
        if n["carrier"] == "ticket":
            n["input_modality"] = "structured_ticket"
            n["ticket_payload"]["record_id"] = f"EXP{n['timestamp'].replace('-', '').replace(':', '').replace(' ', '')}{idx_n + 1:02d}"
        else:
            n.setdefault("input_modality", "natural_language")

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

    ckpt_map = {
        "Stage1_Freeze": _find_idx(mig_old_nodes[-1]),
        "During_TTL": _find_idx(during_ttl_node),
        "After_TTL": _find_idx(clarify_node),
        "Migration_Mid": _find_idx(mig_new_nodes[1]),
        "Migration_Promoted": _find_idx(mig_new_nodes[-1]),
    }

    enriched_nodes, final_state, snapshots = run_state_machine(
        nodes, frequency_bands=freq_bands, checkpoint_indices=ckpt_map
    )

    # Blueprint-First Three-Layer Memory + time-interval slice enrichment (Sub-table 3 2.1-2.4)
    bp_ctx = {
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
        "ts_conflict": conflict_node["timestamp"],
        "ts_branch_start": branch_start_node["timestamp"],
        "ts_branch_expire": branch_start_node["expires_at"],
        "ts_clarify": clarify_node["timestamp"],
        "ts_overrule": overrule_node["timestamp"],
        "ts_mig_old_start": mig_old_nodes[0]["timestamp"],
        "ts_mig_new_start": mig_new_nodes[0]["timestamp"],
        "ts_mig_promoted": mig_new_nodes[-1]["timestamp"],
    }
    memory_blueprint = build_user_memory_blueprint(persona, bp_ctx, frequency_bands=freq_bands)
    for snap in snapshots:
        sliced = slice_blueprint_at_timestamp(memory_blueprint, enriched_nodes, snap["timestamp"])
        snap["gold_memory_state"]["semantic_memory"]["subtypes"] = sliced["semantic_memory"]["subtypes"]
        snap["blueprint_sliced_state"] = sliced
    final_sliced = slice_blueprint_at_timestamp(memory_blueprint, enriched_nodes, enriched_nodes[-1]["timestamp"])
    final_state["semantic_memory"]["subtypes"] = final_sliced["semantic_memory"]["subtypes"]

    last_stage_a_dt = datetime.strptime(enriched_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")
    during_ttl_dt = datetime.strptime(during_ttl_node["timestamp"], "%Y-%m-%d %H:%M:%S")

    story_ctx = {
        "primary_app": primary_app,
        "primary_sub": p_sub,
        "primary_kqi": p_kqi,
        "primary_kqi_initial": p_kqi_init,
        "primary_alias": alias_text,
        "primary_occurrence_count": len(primary_nodes) + 2,
        "primary_node_ids": [n["node_id"] for n in primary_nodes] + [conflict_node["node_id"]],
        "alias_node_id": alias_dlg["node_id"],
        "conflict_node_id": conflict_node["node_id"],
        "overrule_node_id": overrule_node["node_id"],
        "overruled_strategy_id": proc_overcautious_id,
        "branch_app": branch_app,
        "branch_sub": b_sub,
        "branch_kqi": b_kqi,
        "branch_start_node_id": branch_start_node["node_id"],
        "branch_occurrence_count": len(branch_tickets) + 1,
        "during_ttl_dt": during_ttl_dt,
        "consult_app": consult_app,
        "consult_sub": c_sub,
        "consult_node_id": consult_node["node_id"],
        "weak_app": weak_app,
        "weak_sub": w_sub,
        "weak_kqi": w_kqi,
        "weak_occurrence_count": len(weak_nodes),
        "weak_node_ids": [n["node_id"] for n in weak_nodes],
        "clarify_node_id": clarify_node["node_id"],
        "mig_old_app": mig_old_app,
        "mig_old_node_ids": [n["node_id"] for n in mig_old_nodes],
        "mig_new_app": mig_new_app,
        "mig_new_sub": mig_new_sub,
        "mig_new_kqi": mig_new_kqi,
        "mig_new_node_ids": [n["node_id"] for n in mig_new_nodes],
        "unseen_app": unseen_app,
        "unseen_sub": rule_engine.apps[unseen_app]["sub_services"][0],
        "v_main": v_main,
        "v_branch": v_branch,
        "v_edge": v_edge,
        "v_ent": v_ent,
        "smooth_ref_node": smooth_ref_node,
        "same_day_pair": (same_day_s1, same_day_s2),
        "stall_ref_node": stall_ref_node,
        "noise_node_ids": [n["node_id"] for n in noise_nodes],
        "peak_h": peak_h,
        "last_stage_a_dt": last_stage_a_dt,
    }

    stage_b_cases = [
        build_probe_spec(persona, task, t_idx, story_ctx, rule_engine, rng)
        for t_idx, task in enumerate(tasks)
    ]

    # Sync sample_factor_card with ACTUAL realized typo/optional/modality counts!
    fc = copy.deepcopy(fc)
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

    return {
        "persona_id": uid,
        "partition": persona["partition"],
        "source_seed_id": persona["source_seed_id"],
        "e4_enabled": persona.get("e4_enabled", False),
        "noise_band": fc["noise_band"],
        "sample_factor_card": fc,
        "profile": persona,
        "memory_blueprint": memory_blueprint,
        "stage_a_events": enriched_nodes,
        "multi_point_snapshots": snapshots,
        "final_gold_memory_state": final_state,
        "stage_b_eval_cases": stage_b_cases,
    }
