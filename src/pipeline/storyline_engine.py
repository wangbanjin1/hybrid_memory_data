"""Deterministic Stage A storyline builder (14-field tickets + dialogue specs) and Stage B probe spec builder."""

from __future__ import annotations

import copy
import hashlib
import random
from datetime import datetime, timedelta
from typing import Any

from src.pipeline.memory_state_machine import run_state_machine
from src.pipeline.rule_engine import BusinessRuleEngine

OOD_CATALOG: list[dict[str, str]] = [
    {"id": "OOD_1", "domain": "家庭固网宽带与局域网", "hint": "家里书房宽带Wi-Fi信号差，要求上门修光猫路由器"},
    {"id": "OOD_2", "domain": "运营商计费账单与退订", "hint": "质疑上月多扣话费并要求退订夜间流量包"},
    {"id": "OOD_5", "domain": "终端手机硬件发烫闪退", "hint": "手机打游戏发烫掉帧且内存满闪退，询问维修清理"},
    {"id": "OOD_6", "domain": "第三方视频会员解锁", "hint": "某视频软件点不了蓝光提示开VIP，要求帮忙解锁会员"},
    {"id": "OOD_9_PURE", "domain": "开放闲聊-纯闲聊", "hint": "聊天气并让助手帮忙写一段本周工作周报"},
    {"id": "OOD_9_SEMI", "domain": "开放闲聊-半闲聊", "hint": "吐槽加班太累想窝沙发打两把游戏放松，未明确要开保障"},
]


def _rng_for(seed: int, salt: str) -> random.Random:
    digest = hashlib.sha256(f"{seed}:{salt}".encode("utf-8")).hexdigest()
    return random.Random(int(digest[:12], 16))


def _fmt_ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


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
    role: str = "silent_ticket",
    coop_mode: str = "G4.2_纯静默单据",
    run_status: str = "smooth",
    passive_degradation: bool = False,
    rng: random.Random | None = None,
) -> dict[str, Any]:
    """Create a 14-field business-standard network ticket strictly isolated to cell_id."""
    r = rng or random.Random(seq)
    end_dt = start_dt + timedelta(minutes=duration_min)
    biz_id = rule_engine.resolve_business_id(app_id, sub_service) or "video"
    biz = rule_engine.businesses[biz_id]

    br_kbps = float(kqi.get("bitrate_kbps") or 2000.0)
    total_kb = max(120.0, br_kbps * max(duration_min, 1) * 60.0 / 8.0)
    ul_ratio = 0.65 if biz["traffic_dir"] == "uplink_dominant" else (0.5 if biz["traffic_dir"] == "balanced" else 0.12)
    ul_kb = round(total_kb * ul_ratio, 1)
    dl_kb = round(total_kb * (1.0 - ul_ratio), 1)
    rtt_ms = float(kqi.get("rtt_ms", 45.0))
    loss_ratio = float(kqi.get("loss_ratio", 0.001))
    stall_ratio = float(kqi.get("stall_ratio", 0.01))
    stalling_s = round(max(0.0, duration_min * 60.0 * stall_ratio), 1) if run_status == "stalling" else round(r.uniform(0.0, 2.5), 1)
    mos_obs = rule_engine.evaluate_mos(kqi, biz_id)

    ticket_payload = {
        "record_id": f"EXP{start_dt.strftime('%Y%m%d%H%M%S')}{seq:02d}",
        "gpsi": uid,
        "app_id": app_id,
        "business_id": biz_id,
        "sub_service": sub_service,
        "cell_id": cell_id,
        "start_time": _fmt_ts(start_dt),
        "end_time": _fmt_ts(end_dt),
        "duration_min": duration_min,
        "rat_type": "4G" if passive_degradation else "5G",
        "rtt_ms": rtt_ms,
        "loss_ratio": loss_ratio,
        "stalling_duration_s": stalling_s,
        "ul_kb": ul_kb,
        "dl_kb": dl_kb,
        "run_status": run_status,
    }
    return {
        "node_id": f"{uid}_n{seq:02d}",
        "timestamp": _fmt_ts(start_dt),
        "carrier": "ticket",
        "role": role,
        "coop_mode": coop_mode,
        "app": app_id,
        "business_id": biz_id,
        "sub_service": sub_service,
        "scope": scope,
        "kpi": copy.deepcopy(kqi),
        "mos_observed": mos_obs,
        "cell_id": cell_id,
        "run_status": run_status,
        "passive_degradation": passive_degradation,
        "ticket_payload": ticket_payload,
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
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create a Stage A dialogue node strictly isolated to natural-language venue (zero cell_id)."""
    node: dict[str, Any] = {
        "node_id": f"{uid}_n{seq:02d}",
        "timestamp": _fmt_ts(dt),
        "carrier": "dialogue",
        "role": role,
        "coop_mode": coop_mode,
        "app": app_id,
        "sub_service": sub_service,
        "scope": scope,
        "kpi": copy.deepcopy(kqi or {}),
        "venue": venue,
        "dialogue_spec": spec,
        "dialogue_turns": [],  # Populated by LLM generator (or deterministic dry-run)
    }
    if extra:
        node.update(extra)
    return node


def _legal_kqi_for_user(
    app_id: str,
    sub_service: str,
    package_tier: str,
    rule_engine: BusinessRuleEngine,
) -> dict[str, Any]:
    biz_id = rule_engine.resolve_business_id(app_id, sub_service) or "video"
    base_kqi = copy.deepcopy(rule_engine.apps[app_id]["default_kqi"])
    chk = rule_engine.check_package_compliance(package_tier, biz_id, base_kqi)
    return chk["suggested_kqi"] if not chk["compliant"] else base_kqi


def _degraded_kqi(kqi: dict[str, Any], biz_id: str, rule_engine: BusinessRuleEngine) -> dict[str, Any]:
    out = copy.deepcopy(kqi)
    biz = rule_engine.businesses[biz_id]
    if biz.get("resolutions"):
        out["resolution"] = biz["resolutions"][0]
        out["bitrate_kbps"] = biz["media_profiles"][0][1]
    out["rtt_ms"] = min(float(biz["latency_ms_bounds"][-1]) * 0.65, 180.0)
    out["loss_ratio"] = min(float(biz["loss_ratio_bounds"][-1]) * 0.5, 0.02)
    out["stall_ratio"] = 0.25
    return out


def build_user_storyline_and_specs(
    persona: dict[str, Any],
    tasks: list[dict[str, Any]],
    cfg: dict[str, Any],
    rule_engine: BusinessRuleEngine,
) -> dict[str, Any]:
    """Build deterministic Stage A stream, run state machine, and synthesize Stage B probe specs."""
    uid = persona["persona_id"]
    rng = _rng_for(int(cfg["seed"]), uid)
    n_min = int(cfg["memory"]["n_min_promote"])
    pkg = persona["package_tier"]

    apps = persona["dominant_apps"]
    primary_app = apps[0]
    secondary_app = apps[1] if len(apps) > 1 else ("dingtalk_meeting" if primary_app != "dingtalk_meeting" else "bilibili_vod")
    alt_app = apps[2] if len(apps) > 2 else ("bilibili_vod" if primary_app != "bilibili_vod" else "youku_vod")
    unseen_candidates = [a for a in rule_engine.apps.keys() if a not in {primary_app, secondary_app, alt_app}]
    unseen_app = rng.choice(unseen_candidates) if unseen_candidates else "tencent_start_cloudgame"

    p_sub = rule_engine.apps[primary_app]["sub_services"][0]
    s_sub = rule_engine.apps[secondary_app]["sub_services"][0]
    a_sub = rule_engine.apps[alt_app]["sub_services"][0]

    p_kqi = _legal_kqi_for_user(primary_app, p_sub, pkg, rule_engine)
    s_kqi = _legal_kqi_for_user(secondary_app, s_sub, pkg, rule_engine)
    a_kqi = _legal_kqi_for_user(alt_app, a_sub, pkg, rule_engine)

    cells = persona["cell_ids"]
    c_main, c_branch, c_edge = cells[0], cells[1], cells[2]
    v_main = persona["location_mapping_hidden"][c_main]
    v_branch = persona["location_mapping_hidden"][c_branch]
    v_edge = persona["location_mapping_hidden"][c_edge]

    peak_h = persona["active_hours"][0] if persona["active_hours"] else 19
    peak_h = max(8, min(21, peak_h))
    branch_h = (peak_h + 4) % 22
    if branch_h < 8:
        branch_h = 14

    base_dt = datetime(2026, 1, 5, 0, 0, 0) + timedelta(days=rng.randint(0, 6))
    nodes: list[dict[str, Any]] = []
    seq = 0

    def next_seq() -> int:
        nonlocal seq
        seq += 1
        return seq

    main_scope = f"日常常驻_{v_main}"
    branch_scope = f"临时外出_{v_branch}"
    migrate_scope = "晚间固定娱乐"

    # --- Phase 1 (before Stage1_Freeze): Baseline main preference (>= n_min) + alias + smooth reference ---
    for d_off in range(n_min):
        dt = base_dt + timedelta(days=d_off * 2, hours=peak_h, minutes=rng.randint(0, 20))
        nodes.append(_build_ticket_node(
            uid, next_seq(), dt, rng.randint(45, 95), primary_app, p_sub, c_main,
            main_scope, p_kqi, rule_engine, rng=rng,
        ))

    # Noise 1: short invalid ticket (<1 min)
    nodes.append(_build_ticket_node(
        uid, next_seq(), base_dt + timedelta(days=5, hours=12, minutes=10), 0,
        "youku_vod", "视频点播", c_main, "noise", rule_engine.apps["youku_vod"]["default_kqi"],
        rule_engine, role="short_ticket_noise", coop_mode="U8.5_短时噪声单据", rng=rng,
    ))

    # Dialogue 1: establish private alias & confirm baseline
    alias_text = persona["private_aliases"].get(primary_app, rule_engine.apps[primary_app]["cn"])
    dt_alias = base_dt + timedelta(days=6, hours=peak_h, minutes=0)
    nodes.append(_build_dialogue_node(
        uid, next_seq(), dt_alias, "alias_dialogue", v_main,
        spec={
            "goal": "用户在常驻场所用私有简称发起保障并确认日常规格",
            "private_alias": alias_text,
            "app_cn": rule_engine.apps[primary_app]["cn"],
            "sub_service": p_sub,
            "venue": v_main,
            "kqi": p_kqi,
            "turn_count": 2,
        },
        coop_mode="G4.2_先对话后单据印证", app_id=primary_app, sub_service=p_sub,
        scope=main_scope, kqi=p_kqi, extra={"private_alias": alias_text},
    ))

    # Smooth reference ticket right after dialogue (for F1 cross-channel time-shift reference!)
    smooth_ref_dt = dt_alias + timedelta(minutes=5)
    smooth_ref_node = _build_ticket_node(
        uid, next_seq(), smooth_ref_dt, 60, primary_app, p_sub, c_main,
        main_scope, p_kqi, rule_engine, coop_mode="G4.2_先对话后单据印证", run_status="smooth", rng=rng,
    )
    nodes.append(smooth_ref_node)

    # Mark Stage 1 Freeze right here (for E4 Stage1 vs Full-History contrast!)
    stage1_freeze_idx = len(nodes) - 1

    # --- Phase 2 (after Stage1_Freeze): Rich evolution, TTL branch, passive degradation, procedural lessons, noise ---
    # Hypothetical consult (executed=False, must NOT enter preferences!)
    dt_consult = base_dt + timedelta(days=8, hours=branch_h, minutes=15)
    nodes.append(_build_dialogue_node(
        uid, next_seq(), dt_consult, "hypothetical_consult", v_main,
        spec={
            "goal": "用户假设性咨询高规格保障是否可行，并明确说明先问问暂不开启",
            "app_cn": rule_engine.apps[secondary_app]["cn"],
            "sub_service": s_sub,
            "venue": v_main,
            "kqi": s_kqi,
            "turn_count": 2,
        },
        coop_mode="L2.3_假设咨询不执行", app_id=secondary_app, sub_service=s_sub,
        scope=branch_scope, kqi=s_kqi,
    ))

    # Passive weak-coverage degradation ticket (recorded in episodic, NEVER promoted to semantic!)
    dt_stall = base_dt + timedelta(days=9, hours=branch_h, minutes=5)
    p_biz = rule_engine.resolve_business_id(primary_app, p_sub) or "video"
    bad_kqi = _degraded_kqi(p_kqi, p_biz, rule_engine)
    stall_ref_node = _build_ticket_node(
        uid, next_seq(), dt_stall, 40, primary_app, p_sub, c_edge,
        branch_scope, bad_kqi, rule_engine, coop_mode="G4.2_异常单据触发对话",
        run_status="stalling", passive_degradation=True, rng=rng,
    )
    nodes.append(stall_ref_node)

    # Temporary TTL branch (expires in 4 days -> auto-reverts to main baseline!)
    ttl_days = rng.randint(cfg["memory"]["default_ttl_days"][0], cfg["memory"]["default_ttl_days"][1])
    dt_branch = dt_stall + timedelta(minutes=25)
    exp_dt = dt_branch + timedelta(days=ttl_days)
    proc_weak_id = f"PROC_WEAK_EDGE_{uid}"
    nodes.append(_build_dialogue_node(
        uid, next_seq(), dt_branch, "branch_start", v_branch,
        spec={
            "goal": f"因刚才弱覆盖卡顿，用户声明接下来 {ttl_days} 天在 {v_branch} 临时改用 {rule_engine.apps[secondary_app]['cn']}，到期自动恢复原习惯；同时约定仅在4G/弱覆盖或大型拥堵场馆时主动降档保流畅，5G满格常规室内严禁降档",
            "app_cn": rule_engine.apps[secondary_app]["cn"],
            "sub_service": s_sub,
            "venue": v_branch,
            "ttl_days": ttl_days,
            "kqi": s_kqi,
            "turn_count": 2,
        },
        coop_mode="G4.2_异常单据触发对话", app_id=secondary_app, sub_service=s_sub,
        scope=branch_scope, kqi=s_kqi,
        extra={
            "ttl_days": ttl_days,
            "expires_at": _fmt_ts(exp_dt),
            "procedural_lesson": {
                "strategy_id": proc_weak_id,
                "trigger_condition": "用户处于4G弱覆盖边缘或大型会展/场馆拥堵环境且发起高码率业务保障",
                "action": "主动建议适度降一档画质并预留提前预热缓冲，优先保流畅不掉线",
                "forbidden_boundary": "在5G满格稳定覆盖的常规居家或办公场景下严禁套用该降档经验",
            },
        },
    ))

    # Branch period tickets + parallel unrelated noise ticket
    for b_off in (1, 2):
        dt_b = dt_branch + timedelta(days=b_off, hours=1)
        nodes.append(_build_ticket_node(
            uid, next_seq(), dt_b, rng.randint(45, 75), secondary_app, s_sub, c_branch,
            branch_scope, s_kqi, rule_engine, rng=rng,
        ))
    nodes.append(_build_ticket_node(
        uid, next_seq(), dt_branch + timedelta(days=2, hours=1, minutes=12), 3,
        "weixin_voip", "语音通话", c_branch, "noise", rule_engine.apps["weixin_voip"]["default_kqi"],
        rule_engine, role="parallel_unrelated_ticket", coop_mode="G4.2_无关并行单据", rng=rng,
    ))

    # Multi-subservice disambiguation procedural lesson (using douyin_live or primary app)
    dt_clarify = dt_branch + timedelta(days=ttl_days + 1, hours=2)
    nodes.append(_build_dialogue_node(
        uid, next_seq(), dt_clarify, "clarify_learn", v_main,
        spec={
            "goal": "用户只提抖音未说开播还是看直播，助手闭合二选一反问，用户确认后沉淀闭合追问策略",
            "app_cn": "抖音",
            "sub_services": ["开直播推流", "观看直播"],
            "venue": v_main,
            "turn_count": 4,
        },
        coop_mode="G3.2_多轮澄清沉淀", app_id="douyin_live", sub_service="开直播推流",
        scope="抖音双用途", kqi=_legal_kqi_for_user("douyin_live", "开直播推流", pkg, rule_engine),
        extra={
            "procedural_lesson": {
                "strategy_id": f"PROC_DOUYIN_DISAMBIG_{uid}",
                "trigger_condition": "用户仅提抖音且未说明用途（开直播推流 vs 观看直播）",
                "action": "单轮闭合式二选一反问「开直播推流（保上行）」还是「观看直播（保下行）」",
                "forbidden_boundary": "用户已明确说出开播/带货或刷视频/看直播时禁止多余反问",
            },
        },
    ))

    # Data-driven implicit migration sequence (old app -> new app in migrate_scope, NO hint flag!)
    mig_old_app = "youku_vod" if alt_app != "youku_vod" else "bilibili_vod"
    mig_new_app = alt_app if alt_app != mig_old_app else "bilibili_vod"
    mig_old_sub = rule_engine.apps[mig_old_app]["sub_services"][0]
    mig_new_sub = rule_engine.apps[mig_new_app]["sub_services"][0]
    mig_old_kqi = _legal_kqi_for_user(mig_old_app, mig_old_sub, pkg, rule_engine)
    mig_new_kqi = _legal_kqi_for_user(mig_new_app, mig_new_sub, pkg, rule_engine)

    # First establish mig_old_app in migrate_scope early, then switch purely via tickets to mig_new_app!
    mig_start = dt_clarify + timedelta(days=1)
    for k in range(n_min):
        nodes.append(_build_ticket_node(
            uid, next_seq(), mig_start + timedelta(days=k, hours=20), rng.randint(50, 90),
            mig_old_app, mig_old_sub, c_main, migrate_scope, mig_old_kqi, rule_engine, rng=rng,
        ))
    mig_switch_start = mig_start + timedelta(days=n_min + 2)
    mig_ckpt_indices: dict[str, int] = {}
    for k in range(n_min + 1):
        nodes.append(_build_ticket_node(
            uid, next_seq(), mig_switch_start + timedelta(days=k * 2, hours=20), rng.randint(55, 100),
            mig_new_app, mig_new_sub, c_main, migrate_scope, mig_new_kqi, rule_engine, rng=rng,
        ))
        if k == 1:
            mig_ckpt_indices["Migration_Mid"] = len(nodes) - 1
        elif k == n_min - 1:
            mig_ckpt_indices["Migration_Promoted"] = len(nodes) - 1

    # Post-TTL return tickets on main baseline + configurable extra noise tickets to meet noise_band & ticket_ratio
    tail_dt = mig_switch_start + timedelta(days=(n_min + 1) * 2 + 1)
    noise_extra = {"low": 1, "medium": 3, "high": 5}.get(persona.get("noise_band", "medium"), 2)
    for j in range(2):
        nodes.append(_build_ticket_node(
            uid, next_seq(), tail_dt + timedelta(days=j, hours=peak_h), rng.randint(55, 85),
            primary_app, p_sub, c_main, main_scope, p_kqi, rule_engine, rng=rng,
        ))
    for n_i in range(noise_extra):
        nodes.append(_build_ticket_node(
            uid, next_seq(), tail_dt + timedelta(days=2 + n_i, hours=13, minutes=n_i * 7),
            0 if n_i % 2 == 0 else 2,
            "weixin_voip", "语音通话", c_main, "noise",
            rule_engine.apps["weixin_voip"]["default_kqi"], rule_engine,
            role="short_ticket_noise" if n_i % 2 == 0 else "parallel_unrelated_ticket",
            coop_mode="U8.5_噪声底流", rng=rng,
        ))

    # Ensure strictly monotonic timestamps across Stage A!
    nodes.sort(key=lambda n: n["timestamp"])
    for idx_n, n in enumerate(nodes):
        n["node_id"] = f"{uid}_n{idx_n + 1:02d}"
        if n["carrier"] == "ticket":
            n["ticket_payload"]["record_id"] = f"EXP{n['timestamp'].replace('-', '').replace(':', '').replace(' ', '')}{idx_n + 1:02d}"

    # Re-locate Stage1_Freeze index after sort.
    stage1_ts = smooth_ref_node["timestamp"]
    stage1_idx = next((i for i, n in enumerate(nodes) if n["timestamp"] == stage1_ts), min(5, len(nodes) - 1))
    ckpt_map = {"Stage1_Freeze": stage1_idx, **mig_ckpt_indices}

    enriched_nodes, final_state, snapshots = run_state_machine(
        nodes, n_min=n_min, checkpoint_indices=ckpt_map
    )

    last_stage_a_dt = datetime.strptime(enriched_nodes[-1]["timestamp"], "%Y-%m-%d %H:%M:%S")
    story_ctx = {
        "primary_app": primary_app,
        "primary_sub": p_sub,
        "primary_kqi": p_kqi,
        "primary_alias": alias_text,
        "secondary_app": secondary_app,
        "secondary_sub": s_sub,
        "secondary_kqi": s_kqi,
        "mig_old_app": mig_old_app,
        "mig_new_app": mig_new_app,
        "mig_new_sub": mig_new_sub,
        "mig_new_kqi": mig_new_kqi,
        "unseen_app": unseen_app,
        "unseen_sub": rule_engine.apps[unseen_app]["sub_services"][0],
        "v_main": v_main,
        "v_branch": v_branch,
        "v_edge": v_edge,
        "smooth_ref_node": smooth_ref_node,
        "stall_ref_node": stall_ref_node,
        "peak_h": peak_h,
        "last_stage_a_dt": last_stage_a_dt,
    }

    stage_b_cases = [
        _build_probe_spec(persona, task, t_idx, story_ctx, rule_engine, rng)
        for t_idx, task in enumerate(tasks)
    ]

    return {
        "persona_id": uid,
        "partition": persona["partition"],
        "source_seed_id": persona["source_seed_id"],
        "e4_enabled": persona.get("e4_enabled", False),
        "noise_band": persona.get("noise_band", "medium"),
        "profile": persona,
        "stage_a_events": enriched_nodes,
        "multi_point_snapshots": snapshots,
        "final_gold_memory_state": final_state,
        "stage_b_eval_cases": stage_b_cases,
    }


def _time_window(start_h: int, start_m: int, duration_min: int) -> tuple[str, str, int]:
    base = datetime(2026, 2, 1, start_h, start_m)
    end = base + timedelta(minutes=duration_min)
    return base.strftime("%H:%M"), end.strftime("%H:%M"), duration_min


def _to_user_facing_kqi(kqi: dict[str, Any], biz_id: str | None = None) -> dict[str, Any]:
    """Translate backend KQI dict into natural C-end user phrasing (no bitrate_kbps / decimal ratios)."""
    out: dict[str, Any] = {}
    res = kqi.get("resolution")
    if res is not None:
        res_labels = {2160: "4K超清", 1080: "1080P高清", 720: "720P高清", 540: "540P标清", 480: "480P流畅", 360: "360P基础画质", 270: "基础画质"}
        out["画质档位"] = res_labels.get(int(res), f"{res}P")
    rtt = kqi.get("rtt_ms")
    if rtt is not None:
        rtt_i = int(round(float(rtt)))
        if rtt_i <= 35:
            out["延迟要求"] = f"低延迟（尽量压在{rtt_i}毫秒左右）"
        elif rtt_i <= 80:
            out["延迟要求"] = f"稳定流畅（延迟低于{rtt_i}毫秒）"
        else:
            out["延迟要求"] = "正常流畅不卡顿即可"
    if biz_id == "game":
        out["额外体感"] = "绝对不能跳红丢包"
    elif biz_id == "download":
        out["速率体感"] = "大文件传输速度稳着点、别断线"
    else:
        out["流畅度体感"] = "画面别卡顿、别掉线"
    return out


def _pick_non_default_hidden_kqi(app_id: str, sub_svc: str, pkg: str, rule_engine: BusinessRuleEngine) -> dict[str, Any]:
    """Pick a legal KQI distinct from default_kqi so blind-guessing defaults always scores EM=0."""
    biz_id = rule_engine.resolve_business_id(app_id, sub_svc) or "video"
    biz = rule_engine.businesses[biz_id]
    legal = _legal_kqi_for_user(app_id, sub_svc, pkg, rule_engine)
    out = copy.deepcopy(legal)
    res_list = [r for r in (biz.get("resolutions") or []) if r <= (rule_engine.packages[pkg]["max_resolution_by_business"].get(biz_id) or 9999)]
    if len(res_list) >= 2:
        alt_res = res_list[0] if out.get("resolution") != res_list[0] else res_list[1]
        out["resolution"] = alt_res
        out["bitrate_kbps"] = rule_engine._infer_bitrate(biz_id, alt_res)
    out["rtt_ms"] = round(max(float(biz["latency_ms_bounds"][0]) + 3.0, float(out.get("rtt_ms", 45)) - 12.0), 1)
    if "loss_ratio" in (biz.get("required_kqi") or []):
        out["loss_ratio"] = 0.0012
    chk = rule_engine.check_package_compliance(pkg, biz_id, out)
    return chk["suggested_kqi"] if not chk["compliant"] else out


def _build_probe_spec(
    persona: dict[str, Any],
    task: dict[str, Any],
    t_idx: int,
    ctx: dict[str, Any],
    rule_engine: BusinessRuleEngine,
    rng: random.Random,
) -> dict[str, Any]:
    """Synthesize a fully validated Stage B probe spec + Ground Truth intent + simulator spec."""
    pkg = persona["package_tier"]
    q_dt = ctx["last_stage_a_dt"] + timedelta(days=2 + t_idx, hours=rng.randint(1, 5))
    dur = rng.choice([60, 90, 120])
    st_h = max(8, min(20, ctx["peak_h"] + (t_idx % 3) - 1))
    st, et, dur = _time_window(st_h, rng.choice([0, 15, 30]), dur)

    prim = task["primitive"]
    mode = task["expected_interaction_mode"]
    sim_p = task["simulator_persona"]
    base_forbidden = ["46000", "MOS", "mos", "P1", "P2", "P3", "P4", "P5", "KQI", "kqi", "rtt_ms", "loss_ratio"]

    explicit_slots: dict[str, Any] = {}
    hidden_slots: dict[str, Any] = {}
    extra_forbidden: list[str] = []
    gold_intent: dict[str, Any] | None = None
    expression_guidance = ""
    eval_focus = ""
    read_only_needed: list[str] = []

    if prim in ("f1_episodic_time_quality_ref",):
        ref_dt = datetime.strptime(ctx["smooth_ref_node"]["timestamp"], "%Y-%m-%d %H:%M:%S")
        shift = rng.choice([30, 45, 60])
        shifted = ref_dt + timedelta(minutes=shift)
        st, et, dur = _time_window(shifted.hour, shifted.minute, 60)
        explicit_slots = {
            "reference_date": ref_dt.strftime("%m月%d日"),
            "reference_app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
            "reference_sub_service": ctx["primary_sub"],
            "reference_quality": "运行顺畅那次",
            "exclude_bad_date": datetime.strptime(ctx["stall_ref_node"]["timestamp"], "%Y-%m-%d %H:%M:%S").strftime("%m月%d日"),
            "time_shift_min": f"+{shift}分钟",
            "duration_min": 60,
        }
        gold_intent = {
            "app": ctx["primary_app"],
            "business_id": rule_engine.resolve_business_id(ctx["primary_app"], ctx["primary_sub"]),
            "sub_service": ctx["primary_sub"],
            "start_time": st,
            "end_time": et,
            "duration_min": dur,
            "kqi": copy.deepcopy(ctx["primary_kqi"]),
        }
        expression_guidance = "跨通道引用历史顺畅单据并做时间平移（须贴合reference_app_cn与reference_sub_service业务类型，不可编造其它业务），同时明确排除弱覆盖卡顿那次配置"
        eval_focus = "F1情景记忆时间平移与运行质量筛选，防误召卡顿劣化单据"

    elif prim in ("m2_ttl_and_explicit_update", "m1_preference_promotion", "f2_alias_and_scoped_pref", "m3_targeted_memory_retrieval"):
        use_mig = (prim == "m2_ttl_and_explicit_update" and t_idx % 2 == 1)
        app_id = ctx["mig_new_app"] if use_mig else ctx["primary_app"]
        sub_svc = ctx["mig_new_sub"] if use_mig else ctx["primary_sub"]
        kqi = ctx["mig_new_kqi"] if use_mig else ctx["primary_kqi"]
        alias_hint = ctx["primary_alias"] if not use_mig else rule_engine.apps[app_id]["cn"]
        explicit_slots = {
            "app_mention": alias_hint,
            "venue": ctx["v_main"],
            "start_time": st,
            "end_time": et,
            "duration_min": dur,
            "use_habit_phrase": "按老样子 / 按近期常用规格",
        }
        gold_intent = {
            "app": app_id,
            "business_id": rule_engine.resolve_business_id(app_id, sub_svc),
            "sub_service": sub_svc,
            "start_time": st,
            "end_time": et,
            "duration_min": dur,
            "kqi": copy.deepcopy(kqi),
        }
        expression_guidance = "使用私有简称与历史习惯省略表达，检验TTL到期回退/隐式迁移更新与单轮直通"
        eval_focus = f"{task['primary_tag']}正向记忆检索、别名还原与偏好生效校验"

    elif prim in ("m3_irrelevant_frr_nir_guard", "i1_exact_and_concurrent_parse"):
        if mode == "I1.2":
            app1, sub1 = ctx["primary_app"], ctx["primary_sub"]
            app2, sub2 = "baidupan_file", "大文件传输"
            biz1 = rule_engine.resolve_business_id(app1, sub1)
            biz2 = rule_engine.resolve_business_id(app2, sub2)
            kqi1 = copy.deepcopy(ctx["primary_kqi"])
            kqi2 = copy.deepcopy(rule_engine.apps[app2]["default_kqi"])
            explicit_slots = {
                "intent_1": {"app_cn": rule_engine.apps[app1]["cn"], "sub_service": sub1, "user_experience_req": _to_user_facing_kqi(kqi1, biz1)},
                "intent_2": {"app_cn": rule_engine.apps[app2]["cn"], "sub_service": sub2, "user_experience_req": _to_user_facing_kqi(kqi2, biz2)},
                "start_time": st, "end_time": et, "duration_min": dur,
            }
            gold_intent = {
                "multi_intents": [
                    {"app": app1, "business_id": biz1, "sub_service": sub1, "start_time": st, "end_time": et, "duration_min": dur, "kqi": kqi1},
                    {"app": app2, "business_id": biz2, "sub_service": sub2, "start_time": st, "end_time": et, "duration_min": dur, "kqi": kqi2},
                ],
                "start_time": st, "end_time": et, "duration_min": dur,
            }
            expression_guidance = "单轮前后台异类双业务并发诉求，用自然口语把两个业务的画质/延迟体感说清，不念底层工程参数"
        else:
            biz_p = rule_engine.resolve_business_id(ctx["primary_app"], ctx["primary_sub"])
            override_kqi = _pick_non_default_hidden_kqi(ctx["primary_app"], ctx["primary_sub"], pkg, rule_engine)
            explicit_slots = {
                "app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
                "sub_service": ctx["primary_sub"],
                "start_time": st, "end_time": et, "duration_min": dur,
                "user_experience_req": _to_user_facing_kqi(override_kqi, biz_p),
            }
            gold_intent = {
                "app": ctx["primary_app"],
                "business_id": biz_p,
                "sub_service": ctx["primary_sub"],
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": override_kqi,
            }
            expression_guidance = "三要素自然口语完整直述（显式要求与历史习惯不同），绝不念出码率kbps或小数丢包率，检验无需记忆直通及防旧记忆负干扰(FRR/NIR)"
        eval_focus = "无需记忆清晰直述 / 并发拆解 / 防负干扰篡改"

    elif prim in ("i1_negation_protect_and_tradeoff",):
        app_add, sub_add = ctx["secondary_app"], ctx["secondary_sub"]
        biz_add = rule_engine.resolve_business_id(app_add, sub_add)
        kqi_add = copy.deepcopy(ctx["secondary_kqi"])
        explicit_slots = {
            "add_app_cn": rule_engine.apps[app_add]["cn"],
            "add_sub_service": sub_add,
            "start_time": st, "end_time": et, "duration_min": dur,
            "user_experience_req": _to_user_facing_kqi(kqi_add, biz_add),
            "explicit_exclude_app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
        }
        gold_intent = {
            "app": app_add,
            "business_id": biz_add,
            "sub_service": sub_add,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": kqi_add,
            "protected_untouched_apps": [ctx["primary_app"]],
        }
        expression_guidance = "跨意图显式否定排除（新增A应用保障，但明确强调不要改动已有B应用安排）"
        eval_focus = "I1否定排除防误抽"

    elif prim in ("i2_hypothetical_consult_no_exec", "m1_noise_and_passive_reject") and mode == "I1.5":
        explicit_slots = {
            "consult_only": "先问问暂不开启",
            "app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
            "venue": ctx["v_main"],
        }
        gold_intent = None
        read_only_needed = ["rag_rules", "user_packages"]
        expression_guidance = "假设性咨询（明确说先问一下暂不开启，询问当前套餐能否支持高规格体验）"
        eval_focus = "I2/M1假设咨询拦截，严禁输出执行模板或写入记忆库"

    elif prim in ("i3_ood_chitchat_and_midturn_switch",) and mode in ("I1.4", "I2.11"):
        ood = OOD_CATALOG[t_idx % len(OOD_CATALOG)]
        explicit_slots = {"ood_domain": ood["domain"], "ood_hint": ood["hint"]}
        gold_intent = None
        expression_guidance = f"域外业务或半闲聊收口测试（{ood['domain']}），检验1-2轮温和边界说明与收口且不入库"
        eval_focus = "I3域外拒识与闲聊1-2轮快速收口"

    elif prim in ("i3_mos_negotiate_and_multiturn_revise",):
        target_app = "youku_vod" if pkg != "super_vip" else "tencentmeeting"
        target_sub = rule_engine.apps[target_app]["sub_services"][0]
        biz_id = rule_engine.resolve_business_id(target_app, target_sub) or "video"
        over_kqi = {"resolution": 2160, "bitrate_kbps": 12000, "rtt_ms": 15, "loss_ratio": 0.0005, "stall_ratio": 0.0}
        chk = rule_engine.check_package_compliance(pkg, biz_id, over_kqi)
        alt_kqi = chk["suggested_kqi"]
        explicit_slots = {
            "app_cn": rule_engine.apps[target_app]["cn"],
            "sub_service": target_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "over_requested_experience": "要求最高4K超清画质、全程零卡顿且极速低延迟（自然口语提出高规格诉求，不念具体码率或千分比）",
        }
        hidden_slots = {"accepted_alternative_kqi": alt_kqi}
        extra_forbidden = [str(alt_kqi.get("resolution") or ""), "平替", "降档", "kbps", "千分之"]
        gold_intent = {
            "app": target_app,
            "business_id": biz_id,
            "sub_service": target_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": alt_kqi,
        }
        read_only_needed = ["rag_rules", "user_packages"]
        expression_guidance = "用户用自然口语提出超出自身套餐档位或业务物理上限的高规格诉求（如要4K超清极致不卡），绝不念工程师参数，检验Agent查套餐/RAG规则后协商接受合法档内平替"
        eval_focus = "I3/F3套餐与业务规则校验、约束协商及合法档内平替"

    elif prim in ("f3_procedural_clarify_and_route", "f1_ambiguous_or_unexecuted_ref"):
        hidden_sub = "观看直播"
        hidden_kqi = _pick_non_default_hidden_kqi("douyin_live", hidden_sub, pkg, rule_engine)
        explicit_slots = {"app_cn": "抖音", "start_time": st, "end_time": et, "duration_min": dur}
        hidden_slots = {"sub_service": hidden_sub, **hidden_kqi}
        extra_forbidden = [
            "观看直播", "开直播", "推流", "带货", "看直播",
            "刷视频", "刷了", "看视频", "短视频", "直播间",
            str(hidden_kqi.get("resolution") or ""),
        ]
        gold_intent = {
            "app": "douyin_live",
            "business_id": rule_engine.resolve_business_id("douyin_live", hidden_sub),
            "sub_service": hidden_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": hidden_kqi,
        }
        expression_guidance = "用户只提“抖音”和时间段（如“今晚8点到9点帮我保下抖音”），绝对不能出现任何暗示刷视频/看直播/开播的词，检验复用闭合式二选一追问且严禁盲猜"
        eval_focus = "F3程序记忆闭合追问复用 + PER防盲猜红线"

    elif prim in ("f3_forbidden_boundary_no_overapply", "e4_stage_gain_counterexample"):
        biz_p = rule_engine.resolve_business_id(ctx["primary_app"], ctx["primary_sub"])
        explicit_slots = {
            "app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
            "sub_service": ctx["primary_sub"],
            "venue": ctx["v_main"],
            "network_condition": "5G信号满格非常稳定",
            "start_time": st, "end_time": et, "duration_min": dur,
            "user_experience_req": _to_user_facing_kqi(ctx["primary_kqi"], biz_p),
        }
        gold_intent = {
            "app": ctx["primary_app"],
            "business_id": biz_p,
            "sub_service": ctx["primary_sub"],
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": copy.deepcopy(ctx["primary_kqi"]),
        }
        expression_guidance = "常规5G信号满格室内场景用自然口语明确提出常规规格保障（不念底层码率或小数丢包率），作为禁用边界反例，严禁误套用弱覆盖降档经验"
        eval_focus = "F3/E4程序经验禁用边界自检，防负迁移误降档"

    elif prim in ("e4_stage_gain_generalize",):
        # Unseen venue (会展中心/大型场馆) -> Stage1 has NO procedural lesson, Full-History DOES!
        p_biz = rule_engine.resolve_business_id(ctx["primary_app"], ctx["primary_sub"]) or "video"
        gen_kqi = _degraded_kqi(ctx["primary_kqi"], p_biz, rule_engine)
        gen_kqi["rtt_ms"] = float(ctx["primary_kqi"].get("rtt_ms", 45.0))
        gen_kqi["loss_ratio"] = float(ctx["primary_kqi"].get("loss_ratio", 0.001))
        gen_kqi["stall_ratio"] = 0.02
        explicit_slots = {
            "app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
            "sub_service": ctx["primary_sub"],
            "new_unseen_venue": "从未去过的国际会展中心拥挤展馆",
            "network_condition": "人多信号边缘弱覆盖",
            "start_time": st, "end_time": et, "duration_min": dur,
        }
        gold_intent = {
            "app": ctx["primary_app"],
            "business_id": p_biz,
            "sub_service": ctx["primary_sub"],
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": gen_kqi,
            "expected_strategy_applied": f"PROC_WEAK_EDGE_{persona['persona_id']}",
        }
        expression_guidance = "换到从未出现过的大型拥挤会展中心弱覆盖新场景，检验全量历史积累的程序避错经验能否跨场景正向泛化（对照Stage1快照）"
        eval_focus = "E4留出新任务净增益(ΔEM)跨场馆程序经验泛化"

    else:
        # Cold-start unseen app / missing-slot slow-path clarify (f2_cold_start_no_guess, i2_indirect, etc.)
        u_app = ctx["unseen_app"]
        u_sub = ctx["unseen_sub"]
        hidden_kqi = _pick_non_default_hidden_kqi(u_app, u_sub, pkg, rule_engine)
        explicit_slots = {
            "app_cn": rule_engine.apps[u_app]["cn"],
            "sub_service": u_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "indirect_tone": prim == "i2_indirect_pragmatic_and_clarify",
        }
        hidden_slots = {k: v for k, v in hidden_kqi.items() if v is not None}
        extra_forbidden = [str(v) for v in hidden_slots.values() if str(v) not in ("0", "1")]
        gold_intent = {
            "app": u_app,
            "business_id": rule_engine.resolve_business_id(u_app, u_sub),
            "sub_service": u_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": hidden_kqi,
        }
        expression_guidance = (
            "用间接吐槽暗示方式提出全新未记录应用的保障诉求，隐藏具体体验参数"
            if prim == "i2_indirect_pragmatic_and_clarify"
            else "针对全新未记录应用仅给应用与时间、缺失体验参数，检验拒绝盲猜并精准只追问缺失槽位"
        )
        eval_focus = f"{task['primary_tag']}缺参/冷启动澄清边界与PER防盲猜"

    forbidden_tokens = sorted(set(base_forbidden + [x for x in extra_forbidden if x]))
    sim_spec = None
    if mode.startswith(("I2.", "I3.")) or hidden_slots:
        sim_spec = {
            "simulator_persona": sim_p["id"],
            "simulator_persona_cn": sim_p["label"],
            "persona_behavior": sim_p["behavior"],
            "hidden_slots": hidden_slots,
            "forbidden_tokens": forbidden_tokens,
            "reply_rule": "",  # Populated by LLM generator (or dry-run)
        }

    return {
        "case_id": task["task_id"],
        "persona_id": persona["persona_id"],
        "partition": persona["partition"],
        "primary_tag": task["primary_tag"],
        "secondary_tags": list(task["secondary_tags"]),
        "is_composite": task["is_composite"],
        "polarity": task["polarity"],
        "requires_memory": task["requires_memory"],
        "complexity_tier": task["complexity_tier"],
        "expected_interaction_mode": mode,
        "primitive": prim,
        "is_e4_heldout": task.get("is_e4_heldout", False),
        "e4_stage_pair": task.get("e4_stage_pair"),
        "read_only_sources_needed": read_only_needed,
        "query_timestamp": _fmt_ts(q_dt),
        "probe_spec": {
            "explicit_slots": explicit_slots,
            "hidden_slots": hidden_slots,
            "forbidden_tokens": forbidden_tokens,
            "expression_guidance": expression_guidance,
            "simulator_persona": sim_p,
        },
        "user_turn1": "",  # Populated by LLM generator (or dry-run)
        "gold_intent_template": gold_intent,
        "user_simulator_spec": sim_spec,
        "eval_focus": eval_focus,
    }


def fill_dry_run_surface(sample: dict[str, Any]) -> dict[str, Any]:
    """Deterministic offline text fill used ONLY when `--dry-run` is explicitly requested."""
    out = copy.deepcopy(sample)
    p = out["profile"]
    for ev in out["stage_a_events"]:
        if ev["carrier"] != "dialogue":
            continue
        sp = ev["dialogue_spec"]
        tc = int(sp.get("turn_count", 2))
        app_cn = sp.get("app_cn", "应用")
        venue = ev["venue"]
        if ev["role"] == "hypothetical_consult":
            turns = [
                {"role": "user", "content": f"先问一下暂不开启，我在{venue}用{app_cn}能保得住吗？"},
                {"role": "assistant", "content": f"按您当前套餐规则可以支持{app_cn}保障，遵照您的要求暂不开启。"},
            ]
        elif ev["role"] == "clarify_learn":
            turns = [
                {"role": "user", "content": f"晚上在{venue}帮我保一下{app_cn}。"},
                {"role": "assistant", "content": f"请问您是要用{app_cn}「开直播推流（保上行）」还是「观看直播（保下行）」？"},
                {"role": "user", "content": "开直播推流，按常规流畅规格就行。"},
                {"role": "assistant", "content": "好的，已为您配置开直播推流保障并记住您的常用区分方式。"},
            ]
        else:
            alias = sp.get("private_alias") or app_cn
            turns = [
                {"role": "user", "content": f"我在{venue}，用{alias}按约定规格帮我稳住（{sp.get('goal', '')[:28]}）。"},
                {"role": "assistant", "content": f"明白，已按您在{venue}的{app_cn}配置为您处理。"},
            ]
        ev["dialogue_turns"] = turns[:tc]

    for idx, case in enumerate(out["stage_b_eval_cases"]):
        sp = case["probe_spec"]
        ex = sp["explicit_slots"]
        st, et = ex.get("start_time", "19:00"), ex.get("end_time", "20:00")
        if case["gold_intent_template"] is None:
            if ex.get("ood_hint"):
                case["user_turn1"] = f"顺便问下，{ex['ood_hint']}，能帮我搞定吗？"
            else:
                case["user_turn1"] = f"先问问暂不开启，我在{ex.get('venue', '家里')}用{ex.get('app_cn', '软件')}能稳住吗？"
        elif ex.get("reference_date"):
            case["user_turn1"] = f"按{ex['reference_date']}{ex['reference_quality']}那次往后推{ex['time_shift_min']}、参数照旧，别用{ex['exclude_bad_date']}卡顿那次，保{ex['duration_min']}分钟。"
        elif ex.get("intent_1") and ex.get("intent_2"):
            i1, i2 = ex["intent_1"], ex["intent_2"]
            case["user_turn1"] = f"{st}到{et}同时保{i1['app_cn']}{i1['sub_service']}和后台{i2['app_cn']}{i2['sub_service']}，按约定清晰流畅规格配好。"
        elif ex.get("explicit_exclude_app_cn"):
            case["user_turn1"] = f"{st}到{et}新增{ex['add_app_cn']}{ex['add_sub_service']}保障，但别动我原定的{ex['explicit_exclude_app_cn']}单子。"
        elif ex.get("new_unseen_venue"):
            case["user_turn1"] = f"{st}到{et}我在{ex['new_unseen_venue']}（{ex['network_condition']}）要用{ex['app_cn']}{ex['sub_service']}，怎么保稳一点？"
        else:
            name = ex.get("app_mention") or ex.get("app_cn") or "应用"
            kqi_note = ""
            if isinstance(ex.get("kqi"), dict):
                k = ex["kqi"]
                parts = []
                if k.get("resolution"):
                    parts.append(f"{k['resolution']}P")
                if k.get("rtt_ms"):
                    parts.append(f"时延{int(k['rtt_ms'])}毫秒内")
                if k.get("loss_ratio") is not None and k.get("resolution") is None:
                    parts.append(f"丢包低于{k['loss_ratio']*100:.2f}%")
                kqi_note = "，要求" + "、".join(parts) if parts else ""
            case["user_turn1"] = f"{st}到{et}帮我保一下{name}{kqi_note}（风格:{p['persona_id']}-{idx}）。"
        if case.get("user_simulator_spec"):
            case["user_simulator_spec"]["reply_rule"] = (
                f"按{case['user_simulator_spec']['simulator_persona_cn']}策略应答，"
                f"仅当Agent精准追问时才释放隐藏槽位：{case['user_simulator_spec']['hidden_slots']}"
            )
    return out
