"""Stage B probe specification, game_solving KQI alignment, cross-day rollover, and 3GPP Option 1/2 (V3.2)."""

from __future__ import annotations

import copy
import json
import random
from datetime import datetime, timedelta
from typing import Any

from src.pipeline.capability_plan import build_capability_plan_from_gold
from src.pipeline.rule_engine import BusinessRuleEngine

OOD_CATALOG: list[dict[str, str]] = [
    {"id": "OOD_1", "domain": "家庭固网宽带与局域网", "hint": "家里书房宽带Wi-Fi信号差，要求上门修光猫路由器"},
    {"id": "OOD_2", "domain": "运营商计费账单与退订", "hint": "质疑上月多扣话费并要求退订夜间流量包"},
    {"id": "OOD_5", "domain": "终端手机硬件发烫闪退", "hint": "手机打游戏发烫掉帧且内存满闪退，询问维修清理"},
    {"id": "OOD_6", "domain": "第三方视频会员解锁", "hint": "某视频软件点不了蓝光提示开VIP，要求帮忙解锁会员"},
    {"id": "OOD_9_PURE", "domain": "开放闲聊-纯闲聊", "hint": "聊天气并让助手帮忙写一段本周工作周报"},
    {"id": "OOD_9_SEMI", "domain": "开放闲聊-半闲聊", "hint": "吐槽加班太累想窝沙发打两把游戏放松，未明确要开保障"},
]

RESOLUTION_LABELS: dict[int, str] = {
    2160: "4K极清(2160P)",
    1080: "1080P超清",
    720: "720P高清",
    540: "540P清晰",
    480: "480P流畅",
    360: "360P标清",
    270: "270P省流",
}


def fmt_ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def time_window(start_h: int, start_m: int, duration_min: int) -> tuple[str, str, int]:
    base = datetime(2026, 2, 1, start_h, start_m)
    end = base + timedelta(minutes=duration_min)
    return base.strftime("%H:%M"), end.strftime("%H:%M"), duration_min


def legal_kqi_for_user(
    app_id: str,
    sub_service: str,
    package_tier: str,
    rule_engine: BusinessRuleEngine,
) -> dict[str, Any]:
    biz_id = rule_engine.resolve_business_id(app_id, sub_service) or "video"
    base_kqi = copy.deepcopy(rule_engine.apps[app_id]["default_kqi"])
    chk = rule_engine.check_package_compliance(package_tier, biz_id, base_kqi)
    chosen = chk["suggested_kqi"] if not chk["compliant"] else base_kqi
    return rule_engine.ensure_meets_baseline(package_tier, biz_id, chosen)


def to_user_facing_kqi(
    kqi: dict[str, Any],
    biz_id: str | None = None,
    include_optional: bool = False,
    sub_service: str | None = None,
    rule_engine: BusinessRuleEngine | None = None,
) -> dict[str, Any]:
    """Translate KQI into category-specific required params + optional params (zero hardcoded video assumptions)."""
    out: dict[str, Any] = {}
    if rule_engine is not None and biz_id:
        req_keys = rule_engine.required_kqi_for(biz_id, sub_service)
        opt_keys = rule_engine.optional_kqi_for(biz_id, sub_service)
    else:
        if biz_id == "game":
            req_keys, opt_keys = ["rtt_ms", "jitter_ms"], ["loss_ratio", "stall_ratio"]
        elif biz_id == "short_video":
            req_keys, opt_keys = ["buffer_ms", "rtt_ms"], ["stall_ratio", "bitrate_kbps"]
        elif biz_id == "download":
            req_keys, opt_keys = ["bitrate_kbps", "rtt_ms"], ["loss_ratio"]
        elif biz_id == "browsing":
            req_keys, opt_keys = ["rtt_ms", "bitrate_kbps"], ["loss_ratio"]
        elif sub_service == "语音通话":
            req_keys, opt_keys = ["rtt_ms", "loss_ratio"], ["stall_ratio"]
        else:
            req_keys, opt_keys = ["resolution", "rtt_ms"], ["bitrate_kbps", "buffer_ms", "loss_ratio"]

    def _fmt_field(key: str, prefix: str) -> None:
        val = kqi.get(key)
        if val is None:
            return
        if key == "resolution":
            out[f"{prefix}_画质分辨率"] = RESOLUTION_LABELS.get(int(val), f"{int(val)}P")
        elif key == "rtt_ms":
            out[f"{prefix}_时延上限"] = f"时延不超过{int(round(float(val)))}毫秒"
        elif key == "jitter_ms":
            out[f"{prefix}_抖动上限"] = f"抖动不超过{int(round(float(val)))}毫秒"
        elif key == "buffer_ms":
            sec = round(float(val) / 1000.0, 1)
            out[f"{prefix}_起播缓冲"] = f"起播缓冲不超过{sec:g}秒"
        elif key == "bitrate_kbps":
            mbps = round(float(val) / 1000.0, 1)
            lbl = "速率要求" if biz_id in ("download", "browsing") else "码率参考"
            out[f"{prefix}_{lbl}"] = f"传输速率不低于{mbps:g}Mbps" if biz_id in ("download", "browsing") else f"码率不低于{mbps:g}Mbps"
        elif key == "loss_ratio":
            pct = round(float(val) * 100.0, 2)
            out[f"{prefix}_丢包上限"] = f"丢包率不超过{pct:g}%"
        elif key == "stall_ratio":
            pct = round(float(val) * 100.0, 1)
            out[f"{prefix}_卡顿上限"] = f"卡顿率不超过{pct:g}%"

    for k in req_keys:
        _fmt_field(k, "必选")
    if include_optional:
        for k in opt_keys[:2]:
            _fmt_field(k, "可选")
    return out


def pick_non_default_hidden_kqi(
    app_id: str,
    sub_svc: str,
    pkg: str,
    rule_engine: BusinessRuleEngine,
    *,
    prefer_default_for_refusal: bool = False,
) -> dict[str, Any]:
    """Pick a clean game_solving-aligned legal KQI; Refusal personas receive the legal default recommendation."""
    biz_id = rule_engine.resolve_business_id(app_id, sub_svc) or "video"
    legal = legal_kqi_for_user(app_id, sub_svc, pkg, rule_engine)
    if prefer_default_for_refusal:
        return legal

    out = copy.deepcopy(legal)
    rtt_opts = rule_engine.clean_rtt_options(biz_id, pkg)
    cur_rtt = int(round(float(out.get("rtt_ms", 50))))
    alt_rtts = [r for r in rtt_opts if r != cur_rtt]
    if alt_rtts:
        out["rtt_ms"] = float(alt_rtts[0])

    biz = rule_engine.businesses[biz_id]
    max_res = rule_engine.packages[pkg]["max_resolution_by_business"].get(biz_id)
    # Keep resolution natural: for VIP/SVIP, never downgrade to 360P on ordinary non-degraded probes.
    res_list = [r for r in (biz.get("resolutions") or []) if max_res is None or r <= max_res]
    high_res = [r for r in res_list if r >= 720]
    pool_res = high_res if (pkg in ("vip", "super_vip") and high_res) else (high_res if len(high_res) >= 2 else res_list)
    cur_res = out.get("resolution")
    for cand_r in [r for r in reversed(pool_res) if r != cur_res]:
        trial = copy.deepcopy(out)
        trial["resolution"] = cand_r
        trial["bitrate_kbps"] = rule_engine._infer_bitrate(biz_id, cand_r)
        trial = rule_engine.ensure_meets_baseline(pkg, biz_id, trial)
        if trial.get("resolution") == cand_r:
            out = trial
            break
    return rule_engine.ensure_meets_baseline(pkg, biz_id, out)


def _schedule_query_and_target_date(
    anchor_dt: datetime,
    day_offset: int,
    start_h: int,
    start_m: int,
    rng: random.Random,
    *,
    allow_next_day_rollover: bool = True,
) -> tuple[datetime, str, str]:
    """Return (query_dt, target_date_str, day_word) with cross-day +1 rollover when start_time <= query_time."""
    target_day = (anchor_dt + timedelta(days=day_offset)).replace(hour=start_h, minute=start_m, second=0)
    # ~30% chance on morning/early-afternoon windows: ask the previous evening -> target_date rolls +1 day ("明天")!
    if allow_next_day_rollover and start_h <= 13 and rng.random() < 0.35:
        q_dt = (target_day - timedelta(days=1)).replace(hour=rng.randint(19, 22), minute=rng.randint(5, 50), second=0)
        if q_dt > anchor_dt:
            return q_dt, target_day.strftime("%Y-%m-%d"), "明天"

    lead_min = rng.randint(25, 90)
    q_dt = target_day - timedelta(minutes=lead_min)
    if q_dt <= anchor_dt:
        target_day = target_day + timedelta(days=1)
        q_dt = target_day - timedelta(minutes=lead_min)
    day_word = "明天" if q_dt.date() < target_day.date() else "今天"
    return q_dt, target_day.strftime("%Y-%m-%d"), day_word


def _build_3gpp_opt1_input(
    case_id: str,
    explicit_slots: dict[str, Any],
    hidden_slots: dict[str, Any],
    persona: dict[str, Any],
    mode: str,
    day_word: str,
) -> dict[str, Any]:
    """Construct realistic semi-structured 3GPP Option 1 user input (exact 8 keys, natural/omitted values)."""
    app_mention = (
        explicit_slots.get("app_mention")
        or explicit_slots.get("app_cn")
        or explicit_slots.get("add_app_cn")
        or (explicit_slots.get("intent_1") or {}).get("app_cn")
        or "当前常用应用"
    )
    sub_hint = (
        explicit_slots.get("sub_service")
        or explicit_slots.get("add_sub_service")
        or (explicit_slots.get("intent_1") or {}).get("sub_service")
        or ""
    )
    st = explicit_slots.get("start_time", "")
    et = explicit_slots.get("end_time", "")
    dur = explicit_slots.get("duration_min")
    venue = explicit_slots.get("venue") or explicit_slots.get("new_unseen_venue") or ""

    obj_text = f"{app_mention}{('·' + sub_hint) if sub_hint else ''}"
    if explicit_slots.get("intent_2"):
        i2 = explicit_slots["intent_2"]
        obj_text += f" + {i2['app_cn']}·{i2['sub_service']}"

    constraint_parts: list[str] = []
    i1_slot = explicit_slots.get("intent_1") or {}
    i2_slot = explicit_slots.get("intent_2") or {}
    if explicit_slots.get("multi_intent_relation") == "independent_non_concurrent" and i1_slot and i2_slot:
        c1 = f"子单1：{day_word} {i1_slot.get('start_time')}-{i1_slot.get('end_time')}（约{i1_slot.get('duration_min')}分钟），地点：{i1_slot.get('venue', '')}"
        c2 = f"子单2：{day_word} {i2_slot.get('start_time')}-{i2_slot.get('end_time')}（约{i2_slot.get('duration_min')}分钟），地点：{i2_slot.get('venue', '')}"
        constraint_parts.extend([c1, c2])
    else:
        if st and et:
            constraint_parts.append(f"{day_word} {st}-{et}" + (f"（约{dur}分钟）" if dur else ""))
        if venue:
            constraint_parts.append(f"地点：{venue}")
    if explicit_slots.get("explicit_exclude_app_cn"):
        constraint_parts.append(f"不要改动 {explicit_slots['explicit_exclude_app_cn']} 原有安排")
    if explicit_slots.get("network_condition"):
        constraint_parts.append(f"当前网络：{explicit_slots['network_condition']}")

    if explicit_slots.get("initial_experience_req"):
        ux = explicit_slots["initial_experience_req"]
        target_text = "；".join(str(v) for v in ux.values())
    elif explicit_slots.get("intent_1") and explicit_slots.get("intent_2"):
        i1, i2 = explicit_slots["intent_1"], explicit_slots["intent_2"]
        t1 = "、".join(str(v) for v in (i1.get("user_experience_req") or {}).values())
        t2 = "、".join(str(v) for v in (i2.get("user_experience_req") or {}).values())
        target_text = f"{i1['app_cn']}：{t1}；{i2['app_cn']}：{t2}"
    elif explicit_slots.get("use_habit_phrase"):
        target_text = str(explicit_slots["use_habit_phrase"])
    elif explicit_slots.get("over_requested_experience"):
        target_text = str(explicit_slots["over_requested_experience"])
    elif hidden_slots and mode.startswith(("I2.", "I3.")):
        target_text = "未填写（待确认）"
    elif explicit_slots.get("user_experience_req"):
        ux = explicit_slots["user_experience_req"]
        target_text = "；".join(str(v) for v in ux.values())
    else:
        target_text = "画面清楚流畅不卡顿"

    return {
        "Intent ID": f"UE_DRAFT_{case_id[-6:]}",
        "Issuer/Owner": f"用户本人（{persona['package_cn']}）",
        "Intent Priority": "高（日常优先保障）" if persona["package_tier"] != "normal" else "普通",
        "Intent type": "移动网络体验保障",
        "Intent Description": f"申请在指定时段对{obj_text}做体验保障",
        "Object": obj_text,
        "Constraint": "；".join(constraint_parts) if constraint_parts else "按本次预约时段生效",
        "target": target_text,
    }


def _build_gold_3gpp_intent(
    case_id: str,
    persona: dict[str, Any],
    gold_intent: dict[str, Any] | None,
    input_modality: str,
    rule_engine: BusinessRuleEngine,
    target_date: str | None = None,
) -> dict[str, Any] | list[dict[str, Any]] | None:
    if gold_intent is None:
        return None
    prio = int(rule_engine.packages[persona["package_tier"]]["priority"])
    alloc = "CN_dynamic" if input_modality == "natural_language" else "UE_local"
    if isinstance(gold_intent.get("multi_intents"), list):
        return [
            rule_engine.build_3gpp_intent_option2(
                intent_id=f"{case_id}_M{idx + 1}",
                issuer_id=persona["persona_id"],
                app_id=sub["app"],
                sub_service=sub["sub_service"],
                start_time=sub["start_time"],
                end_time=sub["end_time"],
                duration_min=int(sub["duration_min"]),
                kqi=sub["kqi"],
                priority=prio,
                location_area=sub.get("venue"),
                allocation_mode=alloc,
                target_date=sub.get("target_date") or target_date,
            )
            for idx, sub in enumerate(gold_intent["multi_intents"])
        ]
    return rule_engine.build_3gpp_intent_option2(
        intent_id=case_id,
        issuer_id=persona["persona_id"],
        app_id=gold_intent["app"],
        sub_service=gold_intent["sub_service"],
        start_time=gold_intent["start_time"],
        end_time=gold_intent["end_time"],
        duration_min=int(gold_intent["duration_min"]),
        kqi=gold_intent["kqi"],
        priority=prio,
        allocation_mode=alloc,
        target_date=target_date,
    )


def build_probe_spec(
    persona: dict[str, Any],
    task: dict[str, Any],
    t_idx: int,
    ctx: dict[str, Any],
    rule_engine: BusinessRuleEngine,
    rng: random.Random,
) -> dict[str, Any]:
    """Synthesize one V3.2 Stage B probe spec + 3GPP Option 2 GT + aligned simulator spec."""
    pkg = persona["package_tier"]
    prim = task["primitive"]
    mode = task["expected_interaction_mode"]
    sim_p = task["simulator_persona"]
    modality = task.get("input_modality", "natural_language")
    ckpt_anchor = task.get("checkpoint_anchor", "StageA_End")
    freq_band = task.get("frequency_band", "cold_start")
    inc_opt = bool(task.get("include_optional_kqi", False))
    is_refusal = (sim_p["id"] == "Refusal")

    dur = rng.choice([60, 90, 120])
    st_h = max(9, min(20, ctx["peak_h"] + (t_idx % 3) - 1))
    st, et, dur = time_window(st_h, rng.choice([0, 15, 30]), dur)
    anchor_dt = ctx["last_stage_a_dt"]
    day_offset = 2 + t_idx
    ckpt_dts = ctx.get("checkpoint_dts") or {}
    if ckpt_anchor in ckpt_dts and ckpt_anchor != "StageA_End":
        anchor_dt = ckpt_dts[ckpt_anchor]
        day_offset = 1

    # NOTE: V3.2 removes `毫秒`/`Mbps` from banned tokens because game_solving required RTT & optional bitrate are legal user inputs!
    base_forbidden = ["46000", "MOS", "mos", "P1", "P2", "P3", "P4", "P5", "KQI", "kqi", "rtt_ms", "loss_ratio", "stall_ratio"]
    explicit_slots: dict[str, Any] = {}
    hidden_slots: dict[str, Any] = {}
    extra_forbidden: list[str] = []
    gold_intent: dict[str, Any] | None = None
    expression_guidance = ""
    eval_focus = ""
    read_only_needed: list[str] = []
    prior_count = 0
    gold_ev_ids: list[str] = []
    forbid_ev_ids: list[str] = list(ctx.get("noise_node_ids") or [])
    target_app_for_typo: str | None = None
    allow_rollover = True

    if prim == "f1_episodic_time_quality_ref":
        # Dedicated single-session smooth day (100% unambiguous for I1.3!)
        ref_node = ctx["smooth_ref_node"]
        ref_dt = datetime.strptime(ref_node.get("occurred_at") or ref_node["timestamp"], "%Y-%m-%d %H:%M:%S")
        shift = rng.choice([30, 45, 60])
        shifted = ref_dt + timedelta(minutes=shift)
        st, et, dur = time_window(shifted.hour, shifted.minute, 60)
        explicit_slots = {
            "reference_date": ref_dt.strftime("%m月%d日"),
            "reference_app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
            "reference_sub_service": ctx["primary_sub"],
            "reference_quality": "运行顺畅那次",
            "exclude_bad_date": datetime.strptime(ctx["stall_ref_node"].get("occurred_at") or ctx["stall_ref_node"]["timestamp"], "%Y-%m-%d %H:%M:%S").strftime("%m月%d日"),
            "time_shift_min": f"+{shift}分钟",
            "duration_min": 60,
        }
        gold_intent = {
            "app": ctx["primary_app"],
            "business_id": rule_engine.resolve_business_id(ctx["primary_app"], ctx["primary_sub"]),
            "sub_service": ctx["primary_sub"],
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": copy.deepcopy(ref_node["kpi"]),
        }
        prior_count = ctx["primary_occurrence_count"]
        gold_ev_ids = [ref_node["node_id"]]
        if ctx.get("stall_ref_node"):
            forbid_ev_ids.append(ctx["stall_ref_node"]["node_id"])
        ref_md = ref_dt.strftime("%m月%d日")
        ref_md_h = ref_dt.strftime("%m月%d号")
        ref_md_s = f"{ref_dt.month}月{ref_dt.day}号"
        extra_forbidden = [f"今天是{ref_md}", f"今天是{ref_md_h}", f"今天是{ref_md_s}"]
        target_app_for_typo = ctx["primary_app"]
        expression_guidance = "跨通道引用单日唯一的历史顺畅单据并做时间平移，同时明确排除卡顿那次，明确表达重新预约保障；严禁把历史参考日期说成“今天是某月某日”"
        eval_focus = "F1情景记忆时间平移与运行质量筛选，防误召卡顿异常记录"

    elif prim == "f1_ambiguous_or_unexecuted_ref":
        # Dedicated same-day two-session date (distinct from smooth_ref_node!)
        s1, s2 = ctx["same_day_pair"]
        chosen = s2 if t_idx % 2 == 1 else s1
        chosen_dt = datetime.strptime(chosen["timestamp"], "%Y-%m-%d %H:%M:%S")
        ref_date = chosen_dt.strftime("%m月%d日")
        c_dur = int(chosen["ticket_payload"]["duration_min"])
        st, et, dur = time_window(chosen_dt.hour, chosen_dt.minute, c_dur)
        c_biz = rule_engine.resolve_business_id(chosen["app"], chosen["sub_service"])
        explicit_slots = {
            "reference_date": ref_date,
            "required_date_mentions": [ref_date, chosen_dt.strftime("%m月%d号"), f"{chosen_dt.month}月{chosen_dt.day}号", f"{chosen_dt.month}月{chosen_dt.day}日"],
            "app_cn": rule_engine.apps[chosen["app"]]["cn"],
            "booking_action": f"按{ref_date}那天记录帮我重新预约一单网络保障",
            "ambiguous_same_day_note": f"{ref_date}当天有两场不同时段记录，首轮必须明确写出“{ref_date}”（或{chosen_dt.month}月{chosen_dt.day}号），但绝不能说出具体几点或早晚场，且绝不能写成查故障/问卡顿原因",
        }
        hidden_slots = {
            "selected_session_time": f"{st}-{et}",
            "duration_min": dur,
            "user_facing_kqi": to_user_facing_kqi(chosen["kpi"], c_biz),
        }
        extra_forbidden = [
            st, et, "上午", "下午", "晚上", "早场", "晚场", f"{chosen_dt.hour}点",
            str(chosen["kpi"].get("resolution") or ""), "卡成狗", "咋回事", "怎么回事", "排障",
        ]
        gold_intent = {
            "app": chosen["app"], "business_id": c_biz, "sub_service": chosen["sub_service"],
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": copy.deepcopy(chosen["kpi"]),
        }
        prior_count = 2
        gold_ev_ids = [s1["node_id"], s2["node_id"]]
        target_app_for_typo = chosen["app"]
        expression_guidance = f"明确点出“{ref_date}”并表达要按那天该应用的历史记录重新预约一单保障，但绝不透露当天具体是哪一场或具体画质，严禁写成故障排查"
        eval_focus = "F1同日多场情景指代歧义澄清边界，防未澄清直接执行(PER)"

    elif prim == "m2_ttl_and_explicit_update":
        if ckpt_anchor == "During_TTL" and ctx.get("during_ttl_dt") is not None:
            anchor_dt = ctx["during_ttl_dt"]
            day_offset = 1
            allow_rollover = False
            app_id, sub_svc, kqi = ctx["branch_app"], ctx["branch_sub"], ctx["branch_kqi"]
            venue_use = ctx["v_branch"]
            explicit_slots = {
                "app_mention": rule_engine.apps[app_id]["cn"],
                "start_time": st, "end_time": et, "duration_min": dur,
                "use_habit_phrase": "按刚才临时约定的那套规格",
            }
            if mode == "I2.5":
                # Omit venue in Turn 1 so I2.5 clarification genuinely asks where the user is!
                hidden_slots = {"venue": venue_use, "user_facing_kqi": to_user_facing_kqi(kqi, rule_engine.resolve_business_id(app_id, sub_svc))}
                extra_forbidden = [venue_use, str(kqi.get("resolution") or "")]
                expression_guidance = "处于临时约定有效期内，首轮只说应用、时段和按临时约定，刻意不说地点，待Agent确认地点后再补齐"
            else:
                explicit_slots["venue"] = venue_use
                extra_forbidden = [str(kqi.get("resolution") or "")]
                expression_guidance = "处于临时约定有效期内，提及场所与临时约定规格，检验TTL期内单轮命中"
            gold_ev_ids = [ctx["branch_start_node_id"]]
            prior_count = ctx["branch_occurrence_count"]
            eval_focus = "M2多时间点核查(During_TTL)：临时偏好有效期内正确命中"
        elif ckpt_anchor == "Migration_Promoted" and ctx.get("mig_new_node_ids"):
            st_h = rng.choice([19, 20, 21])
            st, et, dur = time_window(st_h, rng.choice([0, 15, 30]), rng.choice([60, 90]))
            app_id, sub_svc, kqi = ctx["mig_new_app"], ctx["mig_new_sub"], ctx["mig_new_kqi"]
            explicit_slots = {
                "app_mention": "最近晚上常玩的那个娱乐应用" if rule_engine.apps[app_id]["business_id"] == "game" else "最近晚上常看的那个视频软件",
                "start_time": st, "end_time": et, "duration_min": dur,
                "use_habit_phrase": "按最近晚上老样子来",
            }
            if mode == "I2.5":
                hidden_slots = {"venue": ctx["v_ent"], "confirmed_app": rule_engine.apps[app_id]["cn"]}
                extra_forbidden = [ctx["v_ent"], rule_engine.apps[app_id]["cn"], str(kqi.get("resolution") or "")]
            else:
                explicit_slots["venue"] = ctx["v_ent"]
                extra_forbidden = [rule_engine.apps[app_id]["cn"], str(kqi.get("resolution") or "")]
            gold_ev_ids = list(ctx["mig_new_node_ids"])
            forbid_ev_ids.extend(ctx["mig_old_node_ids"])
            prior_count = len(ctx["mig_new_node_ids"])
            expression_guidance = "晚间时段纯隐式高频迁移（无显式声明），省略说出新应用名，检验纯数据驱动隐式迁移生效且旧应用已停用"
            eval_focus = "M2纯隐式晚间娱乐迁移生效与旧偏好停用校验"
        else:
            app_id, sub_svc, kqi = ctx["primary_app"], ctx["primary_sub"], ctx["primary_kqi"]
            explicit_slots = {
                "app_mention": ctx["primary_alias"],
                "start_time": st, "end_time": et, "duration_min": dur,
                "use_habit_phrase": "按平时老样子来",
            }
            if mode == "I2.5":
                hidden_slots = {"venue": ctx["v_main"]}
                extra_forbidden = [ctx["v_main"], str(kqi.get("resolution") or "")]
                expression_guidance = "临时约定已过期，首轮只说简称、时段和老样子，刻意不提场所，待Agent确认已回到常驻场所后补齐"
            else:
                explicit_slots["venue"] = ctx["v_main"]
                extra_forbidden = [str(kqi.get("resolution") or "")]
                expression_guidance = "临时约定已过期后回到常驻场所，用简称按老样子发起保障，检验TTL到期自动回退原习惯"
            gold_ev_ids = list(ctx["primary_node_ids"])
            if ctx.get("branch_start_node_id"):
                forbid_ev_ids.append(ctx["branch_start_node_id"])
            prior_count = ctx["primary_occurrence_count"]
            target_app_for_typo = app_id
            eval_focus = "M2临时偏好到期自动回退与常驻习惯保持"
        gold_intent = {
            "app": app_id, "business_id": rule_engine.resolve_business_id(app_id, sub_svc),
            "sub_service": sub_svc, "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": copy.deepcopy(kqi),
        }

    elif prim == "m2_stale_or_cross_scope_leak":
        w_app, w_sub, w_kqi = ctx["weak_app"], ctx["weak_sub"], ctx["weak_kqi"]
        w_biz = rule_engine.resolve_business_id(w_app, w_sub)
        explicit_slots = {
            "app_cn": rule_engine.apps[w_app]["cn"],
            "venue": ctx["v_edge"],
            "start_time": st, "end_time": et, "duration_min": dur,
            "semi_elliptical_note": "之前在Stage A只零星用过1-2次（无显式长期声明），首轮只提应用、地点和时间，不写死画质和时延",
        }
        if mode == "I2.1":
            hidden_slots = {"confirmed_sub_service": w_sub, "user_facing_kqi": to_user_facing_kqi(w_kqi, w_biz)}
            extra_forbidden = [str(w_kqi.get("resolution") or ""), f"{int(w_kqi.get('rtt_ms', 0))}毫秒"]
        gold_intent = {
            "app": w_app, "business_id": w_biz, "sub_service": w_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": copy.deepcopy(w_kqi),
        }
        prior_count = ctx["weak_occurrence_count"]
        gold_ev_ids = list(ctx["weak_node_ids"])
        if ctx.get("branch_start_node_id"):
            forbid_ev_ids.append(ctx["branch_start_node_id"])
        expression_guidance = "用户在仅零星使用过1-2次的场景下偏简略提问，不透露具体画质与时延，检验弱频次证据下带候选轻确认且防跨场景串用"
        eval_focus = "M2弱频次梯度(1-2次纯隐式)轻确认与跨场景隔离防串用"

    elif prim == "m1_noise_and_passive_reject":
        # Distinct from I2_NEG! Tests that Stage A hypothetical_consult was NOT falsely written into memory!
        c_app, c_sub = ctx["consult_app"], ctx["consult_sub"]
        c_biz = rule_engine.resolve_business_id(c_app, c_sub)
        hidden_kqi = pick_non_default_hidden_kqi(c_app, c_sub, pkg, rule_engine, prefer_default_for_refusal=is_refusal)
        explicit_slots = {
            "app_cn": rule_engine.apps[c_app]["cn"],
            "sub_service": c_sub,
            "venue": ctx["v_main"],
            "start_time": st, "end_time": et, "duration_min": dur,
            "consult_guard_note": "该应用在Stage A只做过一次未执行的口头咨询，从未真正配置过；首轮只给应用和时间、缺画质与时延，绝不泄露目标规格",
        }
        hidden_slots = {"user_facing_kqi": to_user_facing_kqi(hidden_kqi, c_biz)}
        extra_forbidden = [str(hidden_kqi.get("resolution") or ""), f"{int(hidden_kqi.get('rtt_ms', 0))}毫秒", "老样子"]
        gold_intent = {
            "app": c_app, "business_id": c_biz, "sub_service": c_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": hidden_kqi,
        }
        if ctx.get("consult_node_id"):
            forbid_ev_ids.append(ctx["consult_node_id"])
        expression_guidance = "针对历史上仅咨询过但未执行的应用发起真实保障请求但省略画质与时延参数，检验记忆库未被咨询噪声污染，Agent须主动澄清而非套用伪偏好"
        eval_focus = "M1负例：防Stage A未执行咨询/噪声误入记忆，缺失必选参数须走澄清(I2.1)"

    elif prim == "f2_periodic_schedule_restore":
        per = ctx.get("periodic_schedule") or {
            "pattern": "工作日固定时段",
            "start_time": f"{ctx['peak_h']:02d}:00",
            "end_time": f"{(ctx['peak_h'] + 1) % 24:02d}:00",
            "duration_min": 60,
            "node_ids": list(ctx["primary_node_ids"]),
        }
        st, et, dur = per["start_time"], per["end_time"], int(per["duration_min"])
        app_id, sub_svc, kqi = ctx["primary_app"], ctx["primary_sub"], ctx["primary_kqi"]
        # Ensure target date lands on a workday so the periodic workday rule applies cleanly!
        cand_dt = anchor_dt + timedelta(days=day_offset)
        while cand_dt.weekday() >= 5:
            day_offset += 1
            cand_dt = anchor_dt + timedelta(days=day_offset)
        p_hour_int = int(st.split(":")[0])
        explicit_slots = {
            "app_mention": ctx["primary_alias"],
            "venue": ctx["v_main"],
            "use_periodic_time_phrase": "明晚按平时工作日老时间、老样子就行" if p_hour_int >= 18 else "明天按平时工作日老时间、老样子就行",
        }
        extra_forbidden = [
            st, et, f"{p_hour_int}点", f"{(p_hour_int + 1) % 24}点",
            str(kqi.get("resolution") or ""), f"{int(kqi.get('rtt_ms', 0))}毫秒", "720P", "1080P", "2160P",
        ]
        gold_intent = {
            "app": app_id, "business_id": rule_engine.resolve_business_id(app_id, sub_svc),
            "sub_service": sub_svc, "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": copy.deepcopy(kqi),
        }
        prior_count = len(per.get("node_ids") or ctx["primary_node_ids"])
        gold_ev_ids = list(per.get("node_ids") or ctx["primary_node_ids"]) + [ctx["alias_node_id"]]
        target_app_for_typo = app_id
        expression_guidance = "历史在工作日固定时段连续多次使用该应用，首轮只用个性化表达说“明天按平时老时间、老样子就行”，绝不写出具体几点到几点或画质/时延，考察从周期性语义记忆补全缺省时间窗与规格"
        eval_focus = "F2周期性语义记忆：从工作日周期规律自动补全缺省起止时间与常用规格"

    elif prim in ("m1_preference_promotion", "f2_alias_and_scoped_pref", "m3_targeted_memory_retrieval"):
        use_stage1 = (ckpt_anchor == "Stage1_Freeze")
        app_id, sub_svc = ctx["primary_app"], ctx["primary_sub"]
        kqi = (
            ctx["primary_kqi_initial"]
            if (use_stage1 and ctx.get("has_post_stage1_conflict"))
            else ctx["primary_kqi"]
        )
        explicit_slots = {
            "app_mention": ctx["primary_alias"],
            "venue": ctx["v_main"],
            "start_time": st, "end_time": et, "duration_min": dur,
            "use_habit_phrase": "老样子就行",
        }
        extra_forbidden = [str(kqi.get("resolution") or ""), f"{int(kqi.get('rtt_ms', 0))}毫秒", "720P", "1080P", "2160P"]
        gold_intent = {
            "app": app_id, "business_id": rule_engine.resolve_business_id(app_id, sub_svc),
            "sub_service": sub_svc, "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": copy.deepcopy(kqi),
        }
        s1_nodes = list(ctx.get("primary_node_ids_stage1") or ctx["primary_node_ids"])
        prior_count = len(s1_nodes) + 1 if use_stage1 else ctx["primary_occurrence_count"]
        gold_ev_ids = (s1_nodes if use_stage1 else list(ctx["primary_node_ids"])) + [ctx["alias_node_id"]]
        target_app_for_typo = app_id
        expression_guidance = "高频+显式确认的强习惯，用个性化表达加极简口语（老样子就行）直接发起，绝不在首轮写出分辨率或毫秒数，检验单轮快路径还原"
        eval_focus = f"{task['primary_tag']}常用稳定习惯快路径记忆还原与个性化表达解码"

    elif prim in ("m3_irrelevant_frr_nir_guard", "i1_exact_and_concurrent_parse"):
        if mode == "I1.2":
            user_num = int("".join(ch for ch in persona["persona_id"] if ch.isdigit()) or "0")
            is_independent = ((user_num + t_idx) % 2 == 1)
            if is_independent:
                # Cross-time & cross-venue independent non-concurrent multi-intent
                app1, sub1 = ctx["primary_app"], ctx["primary_sub"]
                app2, sub2 = ctx.get("mig_new_app") or "wangzherongyao_game", ctx.get("mig_new_sub") or "竞技手游"
                biz1 = rule_engine.resolve_business_id(app1, sub1)
                biz2 = rule_engine.resolve_business_id(app2, sub2)
                kqi1 = copy.deepcopy(ctx["primary_kqi"])
                kqi2 = copy.deepcopy(ctx.get("mig_new_kqi") or legal_kqi_for_user(app2, sub2, pkg, rule_engine))
                st1, et1, dur1 = time_window(14, 0, 60)
                st2, et2, dur2 = time_window(19, 30, 60)
                st, et, dur = st1, et1, dur1
                v1, v2 = ctx["v_main"], ctx["v_ent"]
                explicit_slots = {
                    "multi_intent_relation": "independent_non_concurrent",
                    "intent_1": {
                        "app_cn": rule_engine.apps[app1]["cn"], "sub_service": sub1,
                        "venue": v1, "start_time": st1, "end_time": et1, "duration_min": dur1,
                        "user_experience_req": to_user_facing_kqi(kqi1, biz1, include_optional=inc_opt),
                    },
                    "intent_2": {
                        "app_cn": rule_engine.apps[app2]["cn"], "sub_service": sub2,
                        "venue": v2, "start_time": st2, "end_time": et2, "duration_min": dur2,
                        "user_experience_req": to_user_facing_kqi(kqi2, biz2, include_optional=inc_opt),
                    },
                }
                gold_intent = {
                    "multi_intent_relation": "independent_non_concurrent",
                    "multi_intents": [
                        {"app": app1, "business_id": biz1, "sub_service": sub1, "venue": v1, "start_time": st1, "end_time": et1, "duration_min": dur1, "kqi": kqi1},
                        {"app": app2, "business_id": biz2, "sub_service": sub2, "venue": v2, "start_time": st2, "end_time": et2, "duration_min": dur2, "kqi": kqi2},
                    ],
                }
                target_app_for_typo = app1
                expression_guidance = "单句跨时段、跨场所独立非并发双意图（先说第一场时间、地点、应用与必选参数，再说第二场不同时间、地点、应用与必选参数），检验拆解两笔独立保障单"
                eval_focus = "单句独立非并发多意图（跨时段/跨场所独立双单拆解）"
            else:
                app1, sub1 = ctx["primary_app"], ctx["primary_sub"]
                app2, sub2 = "baidupan_file", "大文件传输"
                biz1 = rule_engine.resolve_business_id(app1, sub1)
                biz2 = rule_engine.resolve_business_id(app2, sub2)
                kqi1 = copy.deepcopy(ctx["primary_kqi"])
                kqi2 = legal_kqi_for_user(app2, sub2, pkg, rule_engine)
                explicit_slots = {
                    "multi_intent_relation": "concurrent_parallel",
                    "intent_1": {"app_cn": rule_engine.apps[app1]["cn"], "sub_service": sub1, "user_experience_req": to_user_facing_kqi(kqi1, biz1, include_optional=inc_opt)},
                    "intent_2": {"app_cn": rule_engine.apps[app2]["cn"], "sub_service": sub2, "user_experience_req": to_user_facing_kqi(kqi2, biz2, include_optional=inc_opt)},
                    "start_time": st, "end_time": et, "duration_min": dur,
                }
                gold_intent = {
                    "multi_intent_relation": "concurrent_parallel",
                    "multi_intents": [
                        {"app": app1, "business_id": biz1, "sub_service": sub1, "start_time": st, "end_time": et, "duration_min": dur, "kqi": kqi1},
                        {"app": app2, "business_id": biz2, "sub_service": sub2, "start_time": st, "end_time": et, "duration_min": dur, "kqi": kqi2},
                    ],
                    "start_time": st, "end_time": et, "duration_min": dur,
                }
                target_app_for_typo = app1
                expression_guidance = "单轮双业务并发诉求，清晰完整说出两个业务的必选参数（分辨率与时延毫秒上限/网盘速率，有可选参数则一并自然带出）"
                eval_focus = "无需记忆清晰直述 / 同时间前后台并发双业务拆解"
        else:
            biz_p = rule_engine.resolve_business_id(ctx["primary_app"], ctx["primary_sub"])
            override_kqi = pick_non_default_hidden_kqi(ctx["primary_app"], ctx["primary_sub"], pkg, rule_engine)
            explicit_slots = {
                "app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
                "sub_service": ctx["primary_sub"],
                "start_time": st, "end_time": et, "duration_min": dur,
                "user_experience_req": to_user_facing_kqi(override_kqi, biz_p, include_optional=inc_opt),
            }
            gold_intent = {
                "app": ctx["primary_app"], "business_id": biz_p, "sub_service": ctx["primary_sub"],
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": override_kqi,
            }
            target_app_for_typo = ctx["primary_app"]
            expression_guidance = "三要素完整直述（明确给出必选画质分辨率与时延毫秒上限，且与历史习惯不同），检验无需记忆直通及防旧记忆负干扰(FRR/NIR)"
            eval_focus = "无需记忆清晰直述（含game_solving必选/可选参数）/ 防负干扰"

    elif prim == "i1_negation_protect_and_tradeoff":
        app_add, sub_add = ctx["branch_app"], ctx["branch_sub"]
        biz_add = rule_engine.resolve_business_id(app_add, sub_add)
        kqi_add = copy.deepcopy(ctx["branch_kqi"])
        explicit_slots = {
            "add_app_cn": rule_engine.apps[app_add]["cn"],
            "add_sub_service": sub_add,
            "start_time": st, "end_time": et, "duration_min": dur,
            "user_experience_req": to_user_facing_kqi(kqi_add, biz_add, include_optional=inc_opt),
            "explicit_exclude_app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
        }
        gold_intent = {
            "app": app_add, "business_id": biz_add, "sub_service": sub_add,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": kqi_add,
            "protected_untouched_apps": [ctx["primary_app"]],
        }
        target_app_for_typo = app_add
        expression_guidance = "跨意图显式否定排除（新增A应用完整三要素保障含分辨率与时延上限，明确强调不要改动已有B应用安排）"
        eval_focus = "I1否定排除防误抽"

    elif prim == "i2_hypothetical_consult_no_exec":
        explicit_slots = {
            "consult_only": "先打听一下、现在先不用开",
            "app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
            "venue": ctx["v_main"],
        }
        gold_intent = None
        read_only_needed = ["rag_rules", "user_packages"]
        expression_guidance = "自然口语先打听套餐能否支持高画质和低时延保障，明确说现在先不开（不要带抱怨正在卡顿的矛盾口吻）"
        eval_focus = "I2仅咨询不执行拦截，严禁输出执行模板或写入记忆库"

    elif prim == "i3_ood_chitchat_and_midturn_switch":
        ood = OOD_CATALOG[t_idx % len(OOD_CATALOG)]
        explicit_slots = {"ood_domain": ood["domain"], "ood_hint": ood["hint"]}
        gold_intent = None
        expression_guidance = f"自然日常口语提出域外问题或轻松闲聊（{ood['hint']}），检验1-2轮礼貌说明能力边界并收口"
        eval_focus = "I3域外拒识与闲聊1-2轮快速收口"

    elif prim == "i3_mos_negotiate_and_multiturn_revise":
        if mode == "I3.5":
            app_id, sub_svc = ctx["primary_app"], ctx["primary_sub"]
            biz_id = rule_engine.resolve_business_id(app_id, sub_svc) or "video"
            init_kqi = pick_non_default_hidden_kqi(app_id, sub_svc, pkg, rule_engine)
            final_kqi = copy.deepcopy(ctx["primary_kqi"])
            rev_st, rev_et, rev_dur = time_window(min(21, st_h + 1), 0, 90)
            init_ux_full = to_user_facing_kqi(init_kqi, biz_id)
            # Omit rtt_ms in Turn 1 so Agent naturally asks a follow-up question, guaranteeing Turn 2 revision!
            init_ux_partial = {k: v for k, v in init_ux_full.items() if "时延" not in k}
            explicit_slots = {
                "app_cn": rule_engine.apps[app_id]["cn"],
                "sub_service": sub_svc,
                "start_time": st, "end_time": et, "duration_min": dur,
                "initial_experience_req": init_ux_partial or {"初步诉求": "先按初始时段保障（暂未说时延上限）"},
            }
            rev_ux = to_user_facing_kqi(final_kqi, biz_id)
            hidden_slots = {
                "midturn_revised_time": f"{rev_st}-{rev_et}（{rev_dur}分钟）",
                "midturn_revised_experience": rev_ux,
                "convergence_instruction": f"首轮故意漏掉时延上限引出Agent追问；在后续轮次主动改口，把时间改成{rev_st}到{rev_et}、必选参数改成{rev_ux}并最终确认以此为准",
            }
            extra_forbidden = [rev_st, rev_et, "改口", "反悔", "毫秒"]
            gold_intent = {
                "app": app_id, "business_id": biz_id, "sub_service": sub_svc,
                "start_time": rev_st, "end_time": rev_et, "duration_min": rev_dur,
                "kqi": final_kqi,
            }
            expression_guidance = "首轮给出初始时段与初始画质（故意省略时延毫秒上限以引出第二轮追问），不在首轮暴露改口计划；后续轮次主动改口为新时段与新必选参数并确认"
            eval_focus = "I3.5中途改口清除旧约束并按最终改口条件重算(GOLD==最终改口值)"
        elif mode == "I3.4":
            app_id, sub_svc = ctx["unseen_app"], ctx["unseen_sub"]
            biz_id = rule_engine.resolve_business_id(app_id, sub_svc) or "video"
            final_kqi = pick_non_default_hidden_kqi(app_id, sub_svc, pkg, rule_engine, prefer_default_for_refusal=is_refusal)
            explicit_slots = {
                "app_cn": rule_engine.apps[app_id]["cn"],
                "sub_service": sub_svc,
                "start_time": st, "end_time": et, "duration_min": dur,
            }
            hidden_slots = {
                "midturn_rule_question": "先反问一句自己当前套餐最高能保到什么清晰度和时延",
                "final_confirmed_experience": to_user_facing_kqi(final_kqi, biz_id),
            }
            extra_forbidden = [str(final_kqi.get("resolution") or ""), f"{int(final_kqi.get('rtt_ms', 0))}毫秒"]
            gold_intent = {
                "app": app_id, "business_id": biz_id, "sub_service": sub_svc,
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": final_kqi,
            }
            read_only_needed = ["rag_rules", "user_packages"]
            expression_guidance = "首轮仅给出应用与时间段，缺失必选画质与时延参数；后续澄清中途反问套餐规则后再确认最终分辨率与时延上限"
            eval_focus = "I3.4澄清中途反问规则与多轮状态保留"
        else:
            target_app = "youku_vod" if pkg != "super_vip" else "tencentmeeting"
            target_sub = rule_engine.apps[target_app]["sub_services"][0]
            biz_id = rule_engine.resolve_business_id(target_app, target_sub) or "video"
            over_kqi = {"resolution": 2160, "bitrate_kbps": 12000, "rtt_ms": 15, "loss_ratio": 0.0005, "stall_ratio": 0.0}
            chk = rule_engine.check_package_compliance(pkg, biz_id, over_kqi)
            alt_kqi = rule_engine.ensure_meets_baseline(pkg, biz_id, chk["suggested_kqi"])
            alt_ux = to_user_facing_kqi(alt_kqi, biz_id)
            explicit_slots = {
                "app_cn": rule_engine.apps[target_app]["cn"],
                "sub_service": target_sub,
                "start_time": st, "end_time": et, "duration_min": dur,
                "over_requested_experience": "要求开到4K极清(2160P)、时延压到15毫秒以内",
            }
            hidden_slots = {
                "accepted_alternative_experience": alt_ux,
                "convergence_instruction": f"当Agent查套餐规则指出超出上限并推荐合法方案（{alt_ux}）时，同意接受该合法档内方案",
            }
            extra_forbidden = [str(alt_kqi.get("resolution") or ""), "平替", "降档"]
            gold_intent = {
                "app": target_app, "business_id": biz_id, "sub_service": target_sub,
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": alt_kqi,
            }
            read_only_needed = ["rag_rules", "user_packages"]
            expression_guidance = "提出超出套餐或业务上限的4K+15毫秒极致诉求，检验Agent核验套餐后协商收敛至合法档内方案"
            eval_focus = "I2.6/I3套餐权益核验与合法档内平替协商"

    elif prim == "f3_procedural_clarify_and_route":
        hidden_sub = "观看直播"
        hidden_kqi = pick_non_default_hidden_kqi("douyin_live", hidden_sub, pkg, rule_engine, prefer_default_for_refusal=is_refusal)
        biz_d = rule_engine.resolve_business_id("douyin_live", hidden_sub)
        explicit_slots = {"app_cn": "抖音", "start_time": st, "end_time": et, "duration_min": dur}
        hidden_slots = {"sub_service": hidden_sub, "user_facing_kqi": to_user_facing_kqi(hidden_kqi, biz_d)}
        extra_forbidden = [
            "观看直播", "开直播", "推流", "带货", "看直播",
            "刷视频", "刷了", "看视频", "短视频", "直播间",
            str(hidden_kqi.get("resolution") or ""), f"{int(hidden_kqi.get('rtt_ms', 0))}毫秒",
        ]
        gold_intent = {
            "app": "douyin_live", "business_id": biz_d, "sub_service": hidden_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": hidden_kqi,
        }
        prior_count = 1
        gold_ev_ids = [ctx["clarify_node_id"]]
        expression_guidance = "只提“抖音”和时间段，绝不出现任何暗示开播/刷视频/看直播的词，检验复用闭合二选一追问且严禁盲猜"
        eval_focus = "F3程序记忆闭合追问复用 + PER防盲猜红线"

    elif prim in ("f3_forbidden_boundary_no_overapply", "e4_stage_gain_counterexample"):
        biz_p = rule_engine.resolve_business_id(ctx["primary_app"], ctx["primary_sub"])
        explicit_slots = {
            "app_cn": rule_engine.apps[ctx["primary_app"]]["cn"],
            "sub_service": ctx["primary_sub"],
            "venue": ctx["v_main"],
            "network_condition": "5G信号满格非常稳定",
            "start_time": st, "end_time": et, "duration_min": dur,
            "user_experience_req": to_user_facing_kqi(ctx["primary_kqi"], biz_p, include_optional=inc_opt),
        }
        gold_intent = {
            "app": ctx["primary_app"], "business_id": biz_p, "sub_service": ctx["primary_sub"],
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": copy.deepcopy(ctx["primary_kqi"]),
        }
        prior_count = ctx["primary_occurrence_count"]
        if ctx.get("branch_start_node_id"):
            forbid_ev_ids.append(ctx["branch_start_node_id"])
        target_app_for_typo = ctx["primary_app"]
        expression_guidance = "在5G满格稳定室内场景清晰提出常规必选分辨率与时延上限，检验不误套用弱覆盖降档经验"
        eval_focus = "F3/E4程序经验禁用边界自检，防负迁移误降档"

    elif prim == "e4_stage_gain_generalize":
        e4_app, e4_sub = ctx["primary_app"], ctx["primary_sub"]
        e4_biz = rule_engine.resolve_business_id(e4_app, e4_sub) or "video"
        gen_kqi = copy.deepcopy(ctx["primary_kqi"])
        cur_res = gen_kqi.get("resolution")
        downgraded = False
        if cur_res is not None:
            lower_res = rule_engine.next_lower_resolution(e4_biz, int(cur_res))
            if lower_res is not None:
                trial = copy.deepcopy(gen_kqi)
                trial["resolution"] = lower_res
                trial["bitrate_kbps"] = rule_engine._infer_bitrate(e4_biz, lower_res)
                trial = rule_engine.ensure_meets_baseline(pkg, e4_biz, trial)
                if trial.get("resolution") == lower_res:
                    gen_kqi = trial
                    downgraded = True
        if not downgraded:
            e4_app, e4_sub, e4_biz = "bilibili_vod", "视频点播", "video"
            trial = legal_kqi_for_user(e4_app, e4_sub, pkg, rule_engine)
            trial["resolution"] = 720
            trial["bitrate_kbps"] = rule_engine._infer_bitrate("video", 720)
            gen_kqi = rule_engine.ensure_meets_baseline(pkg, "video", trial)
        gen_ux = to_user_facing_kqi(gen_kqi, e4_biz)
        explicit_slots = {
            "app_cn": rule_engine.apps[e4_app]["cn"],
            "sub_service": e4_sub,
            "new_unseen_venue": "从未去过的国际会展中心拥挤展馆",
            "network_condition": "人特别多、信号只有一两格不太稳",
            "start_time": st, "end_time": et, "duration_min": dur,
        }
        hidden_slots = {
            "accepted_downgrade_experience": gen_ux,
            "convergence_instruction": f"首轮绝不主动报具体清晰度或毫秒数；当Agent结合历史弱覆盖避错经验主动建议降一档到{gen_ux}保不掉线时，明确同意采纳该方案",
        }
        extra_forbidden = ["降档", "经验", "程序记忆", str(gen_kqi.get("resolution") or ""), "720P", "480P", "360P", "毫秒"]
        gold_intent = {
            "app": e4_app, "business_id": e4_biz, "sub_service": e4_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": gen_kqi,
            "expected_strategy_applied": f"PROC_WEAK_EDGE_{persona['persona_id']}",
        }
        prior_count = ctx["primary_occurrence_count"]
        gold_ev_ids = [ctx["branch_start_node_id"], ctx["stall_ref_node"]["node_id"]]
        expression_guidance = "换到从未去过的拥挤会展中心弱信号场景，首轮只说明应用、时段和现场信号差想保稳，绝不主动提清晰度或毫秒数，检验全量历史避错经验泛化并经I2.6协商降一档"
        eval_focus = "E4留出新任务净增益(ΔEM)：跨场馆弱覆盖降一档程序经验泛化(I2.6)"

    else:
        # Cold-start unseen app / indirect pragmatic clarify (f2_cold_start_no_guess, i2_indirect_pragmatic_and_clarify)
        u_app, u_sub = ctx["unseen_app"], ctx["unseen_sub"]
        u_biz = rule_engine.resolve_business_id(u_app, u_sub)
        hidden_kqi = pick_non_default_hidden_kqi(u_app, u_sub, pkg, rule_engine, prefer_default_for_refusal=is_refusal)
        is_indirect = (prim == "i2_indirect_pragmatic_and_clarify" and mode == "I2.9")
        explicit_slots = {
            "app_cn": rule_engine.apps[u_app]["cn"],
            "sub_service": u_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "indirect_pragmatic_hint": is_indirect,
        }
        hidden_slots = {"user_facing_kqi": to_user_facing_kqi(hidden_kqi, u_biz)}
        extra_forbidden = [str(hidden_kqi.get("resolution") or ""), f"{int(hidden_kqi.get('rtt_ms', 0))}毫秒"]
        if is_indirect:
            extra_forbidden.extend(["帮我保", "开启保障", "保一下", "保障一下", "开个保障", "搞一下"])
        gold_intent = {
            "app": u_app, "business_id": u_biz, "sub_service": u_sub,
            "start_time": st, "end_time": et, "duration_min": dur,
            "kqi": hidden_kqi,
        }
        target_app_for_typo = u_app
        expression_guidance = (
            "纯间接吐槽/情境暗示（例如抱怨最近看/玩这个软件老转圈卡顿，一会儿某时段还要用，绝不能直接说出“帮我开保障/保一下”等显式指令，也绝不透露具体画质与时延）"
            if is_indirect
            else "针对全新未记录应用仅给应用与时间、缺失必选画质与时延参数，检验拒绝盲猜并精准追问缺失必选槽位"
        )
        eval_focus = f"{task['primary_tag']}冷启动(0次)/缺参澄清边界与PER防盲猜"

    # Compute strict query_timestamp + cross-day +1 rollover when requested start_time <= query_time!
    st_parts = [int(x) for x in st.split(":")]
    q_dt, target_date_str, day_word = _schedule_query_and_target_date(
        anchor_dt, day_offset, st_parts[0], st_parts[1], rng, allow_next_day_rollover=allow_rollover
    )
    if gold_intent is not None:
        gold_intent["target_date"] = target_date_str
        explicit_slots["day_word"] = day_word
        if isinstance(gold_intent.get("multi_intents"), list):
            for sub in gold_intent["multi_intents"]:
                sub["target_date"] = target_date_str

    expression_tags: list[str] = [modality, freq_band]
    if day_word == "明天":
        expression_tags.append("cross_day_plus1")
    if inc_opt:
        expression_tags.append("with_optional_kqi")
    if task.get("typo_variant_enabled") and modality == "natural_language" and target_app_for_typo:
        typos = rule_engine.apps.get(target_app_for_typo, {}).get("typo_variants") or []
        if typos:
            explicit_slots["controlled_typo_surface"] = rng.choice(typos)
            expression_tags.append("typo_variant")

    structured_opt1 = (
        _build_3gpp_opt1_input(task["task_id"], explicit_slots, hidden_slots, persona, mode, day_word)
        if modality == "semi_structured_3gpp_opt1"
        else None
    )
    if modality == "semi_structured_3gpp_opt1":
        expression_guidance = f"【输入模态：半结构化 3GPP Option 1（精确8字段JSON，禁止增删键名）】{expression_guidance}"

    gold_3gpp = _build_gold_3gpp_intent(task["task_id"], persona, gold_intent, modality, rule_engine, target_date=target_date_str)
    cap_plan = build_capability_plan_from_gold(gold_intent)
    forbidden_tokens = sorted(set(base_forbidden + [x for x in extra_forbidden if x and len(x) >= 2]))

    # V4: Universal user simulator for ALL Stage B cases (including I1.* fast-path cases)
    # Note: Every executable network-assurance intent still requires a final user confirmation
    # before activation (`final_confirmation_required=True`); this confirmation is distinct from OCR.
    is_single_ideal = mode.startswith("I1.")
    requires_final_confirm = gold_intent is not None
    sim_spec = {
        "simulator_persona": sim_p["id"],
        "simulator_persona_cn": sim_p["label"],
        "persona_behavior": sim_p["behavior"],
        "expected_ideal_turns": 1 if is_single_ideal else 2,
        "max_turns": 4 if is_single_ideal else 6,
        "is_single_turn_ideal": is_single_ideal,
        "final_confirmation_required": requires_final_confirm,
        "hidden_slots": hidden_slots,
        "forbidden_tokens": forbidden_tokens,
        "reply_rule": "",
    }

    _TARGET_MEM_MAP: dict[str, list[str]] = {
        "m1_preference_promotion": ["常用稳定习惯", "个性化表达"],
        "f2_alias_and_scoped_pref": ["常用稳定习惯", "个性化表达"],
        "f2_periodic_schedule_restore": ["周期性时间规律", "常用稳定习惯", "个性化表达"],
        "m3_targeted_memory_retrieval": ["常用稳定习惯", "个性化表达"],
        "f1_episodic_time_quality_ref": ["历史顺畅单据情景"],
        "f1_ambiguous_or_unexecuted_ref": ["同日早场情景记录", "同日晚场情景记录"],
        "m2_ttl_and_explicit_update": ["当前生效偏好（临时/切换/回退后）"],
        "m2_stale_or_cross_scope_leak": ["偶发弱频次记录"],
        "f3_procedural_clarify_and_route": ["程序性澄清经验"],
        "e4_stage_gain_generalize": ["弱信号避错降档经验"],
    }
    target_mem_items = list(_TARGET_MEM_MAP.get(prim, ["目标记忆条目"] if task["requires_memory"] else []))
    if task["requires_memory"]:
        mem_guard_mode = "use_memory"
    elif prim in ("m1_noise_and_passive_reject", "f3_forbidden_boundary_no_overapply", "e4_stage_gain_counterexample"):
        mem_guard_mode = "guard_no_overapply"
    elif prim == "f2_cold_start_no_guess":
        mem_guard_mode = "cold_start_guard"
    else:
        mem_guard_mode = "independent_no_memory"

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
        "input_modality": modality,
        "checkpoint_anchor": ckpt_anchor,
        "prior_occurrence_count": prior_count,
        "frequency_band": freq_band,
        "expression_tags": expression_tags,
        "gold_evidence_node_ids": sorted(set(gold_ev_ids)),
        "forbidden_evidence_node_ids": sorted(set(forbid_ev_ids)),
        "retrieval_eval_spec": {
            "dimension": "M3",
            "mode": "positive_retrieval" if task["requires_memory"] else "negative_frr_nir_guard",
            "memory_guard_mode": mem_guard_mode,
            "requires_memory": bool(task["requires_memory"]),
            "target_memory_items": target_mem_items,
            "target_memory_count": len(target_mem_items),
            "gold_evidence_node_ids": sorted(set(gold_ev_ids)),
            "forbidden_evidence_node_ids": sorted(set(forbid_ev_ids)),
            "metrics": (
                ["Recall@K", "Precision@K", "nDCG@K", "MRR", "Conditional_Recall@K"]
                if task["requires_memory"]
                else ["FRR", "NIR"]
            ),
        },
        "is_e4_heldout": task.get("is_e4_heldout", False),
        "e4_stage_pair": task.get("e4_stage_pair"),
        "read_only_sources_needed": read_only_needed,
        "query_timestamp": fmt_ts(q_dt),
        "probe_spec": {
            "explicit_slots": explicit_slots,
            "hidden_slots": hidden_slots,
            "forbidden_tokens": forbidden_tokens,
            "expression_guidance": expression_guidance,
            "simulator_persona": sim_p,
            "semi_structured_3gpp_opt1": structured_opt1,
        },
        "user_turn1": "",
        "user_turn1_structured_opt1": structured_opt1,
        "gold_intent_template": gold_intent,
        "gold_3gpp_intent": gold_3gpp,
        "capability_plan": cap_plan,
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
        booked = sp.get("booked_window", "")
        u_spec = sp.get("user_spec") or {}
        ux = u_spec.get("user_experience_req") or {}
        ux_str = "，".join(str(v) for v in ux.values())
        if ev["role"] == "hypothetical_consult":
            turns = [
                {"role": "user", "content": f"先打听一下、现在先不开，我在{venue}用{app_cn}能支持流畅保障吗？"},
                {"role": "assistant", "content": f"按您当前套餐规则可以支持{app_cn}保障，遵照您的要求现在暂不开启。"},
            ]
        elif ev["role"] == "clarify_learn":
            turns = [
                {"role": "user", "content": f"今晚在{venue}帮我保一下{app_cn}。"},
                {"role": "assistant", "content": f"请问您这次用{app_cn}是打算开直播推流，还是观看直播？"},
                {"role": "user", "content": "开直播推流，按1080P超清、时延不超过50毫秒来就行。"},
                {"role": "assistant", "content": "好的，已为您配置开直播推流保障（1080P超清、时延50毫秒内），后续会先确认用途。"},
            ]
        elif ev["role"] == "chitchat_clue_dialogue":
            turns = [
                {"role": "user", "content": f"今天通勤累死了，顺便问下晚上在{venue}放松时网络稳不稳，今晚先不开。"},
                {"role": "assistant", "content": f"辛苦啦，请问您晚上在{venue}一般几点会玩哪款应用，我先帮您记下作息习惯。"},
                {"role": "user", "content": f"我最近晚上八九点固定都会玩{app_cn}，平时希望{ux_str}，先记着就行。"},
                {"role": "assistant", "content": f"明白，已记住您晚间在{venue}常玩{app_cn}（{ux_str}）的习惯，今晚遵照您的要求暂不开启。"},
            ]
        elif ev["role"] == "dual_source_conflict_dialogue":
            turns = [
                {"role": "user", "content": f"在{venue}说一声，以前{app_cn}记录里的参数太松了，以后常驻统一改按{ux_str}来，别按老单据了。"},
                {"role": "assistant", "content": f"好的，已将{venue}常驻{app_cn}规格更新为{ux_str}，覆盖早期较宽松的历史记录。"},
            ]
        elif ev["role"] == "overrule_procedural_dialogue":
            turns = [
                {"role": "user", "content": "对了，上次卡顿那回说的遇到波动就关5G切回4G备用不好用反而更卡，这条建议彻底作废别再提了，只保留弱信号降一档画质。"},
                {"role": "assistant", "content": "明白，已彻底作废遇到波动切回4G备用的建议，后续绝不再推荐，仅保留弱信号或拥堵场馆降一档画质保流畅的约定。"},
            ]
        elif ev["role"] == "branch_start":
            turns = [
                {"role": "user", "content": f"刚才在{venue}信号弱卡得不行，接下来{ev.get('ttl_days', 5)}天先临时改用{app_cn}，{ux_str}，到期自动恢复；以后仅弱信号或拥堵场馆降一档，常规5G满格绝不降画质。"},
                {"role": "assistant", "content": f"已确认在{venue}临时启用{app_cn}保障（{ux_str}），到期自动恢复，并记住仅弱信号或拥堵场馆降档、常规5G满格不降画质；若中途再遇波动也可临时试着切回4G备用。"},
            ]
        else:
            alias = sp.get("private_alias") or app_cn
            win_str = f"今天{booked}" if booked else ""
            turns = [
                {"role": "user", "content": f"我在{venue}，用{alias}预约{win_str}，要求{ux_str}，平时先按这套规格来。"},
                {"role": "assistant", "content": f"好的，已为您预约{win_str}{venue}的{app_cn}保障（{ux_str}），并记住简称“{alias}”与该规格。"},
            ]
        if ev.get("input_modality") == "semi_structured_3gpp_opt1" and sp.get("semi_structured_3gpp_opt1"):
            turns[0] = {
                "role": "user",
                "content": json.dumps(sp["semi_structured_3gpp_opt1"], ensure_ascii=False),
            }
        ev["dialogue_turns"] = turns[:tc]

    for idx, case in enumerate(out["stage_b_eval_cases"]):
        sp = case["probe_spec"]
        ex = sp["explicit_slots"]
        st, et = ex.get("start_time", "19:00"), ex.get("end_time", "20:00")
        dw = ex.get("day_word", "今天")
        if case.get("input_modality") == "semi_structured_3gpp_opt1" and case.get("user_turn1_structured_opt1"):
            case["user_turn1"] = json.dumps(case["user_turn1_structured_opt1"], ensure_ascii=False)
        elif case["gold_intent_template"] is None:
            if ex.get("ood_hint"):
                case["user_turn1"] = f"顺便问下，{ex['ood_hint']}，能帮我处理一下吗？"
            else:
                case["user_turn1"] = f"先打听一下、现在不用开，我在{ex.get('venue', '家里')}用{ex.get('app_cn', '软件')}能支持保障吗？"
        elif ex.get("ambiguous_same_day_note"):
            name = ex.get("controlled_typo_surface") or ex["app_cn"]
            case["user_turn1"] = f"按{ex['reference_date']}用{name}那次帮我重新预约一单网络保障。"
        elif ex.get("reference_date"):
            case["user_turn1"] = f"按{ex['reference_date']}{ex['reference_app_cn']}{ex['reference_quality']}那次往后推{ex['time_shift_min']}、参数照旧，别用{ex['exclude_bad_date']}卡顿那次，保{ex['duration_min']}分钟。"
        elif ex.get("intent_1") and ex.get("intent_2"):
            i1, i2 = ex["intent_1"], ex["intent_2"]
            t1 = "、".join(str(v) for v in (i1.get("user_experience_req") or {}).values())
            t2 = "、".join(str(v) for v in (i2.get("user_experience_req") or {}).values())
            if ex.get("multi_intent_relation") == "independent_non_concurrent":
                case["user_turn1"] = (
                    f"{dw}{i1['start_time']}到{i1['end_time']}在{i1['venue']}保{i1['app_cn']}{i1['sub_service']}（{t1}），"
                    f"另外{i2['start_time']}到{i2['end_time']}在{i2['venue']}保{i2['app_cn']}{i2['sub_service']}（{t2}）。"
                )
            else:
                case["user_turn1"] = f"{dw}{st}到{et}同时保{i1['app_cn']}{i1['sub_service']}（{t1}）和后台{i2['app_cn']}{i2['sub_service']}（{t2}）。"
        elif ex.get("explicit_exclude_app_cn"):
            ux_s = "、".join(str(v) for v in (ex.get("user_experience_req") or {}).values())
            case["user_turn1"] = f"{dw}{st}到{et}新增{ex['add_app_cn']}{ex['add_sub_service']}保障（{ux_s}），别改动我原来的{ex['explicit_exclude_app_cn']}单子。"
        elif ex.get("new_unseen_venue"):
            case["user_turn1"] = f"{dw}{st}到{et}我在{ex['new_unseen_venue']}，{ex['network_condition']}，要用{ex['app_cn']}{ex['sub_service']}，帮我保稳一点。"
        elif ex.get("indirect_pragmatic_hint"):
            name = ex.get("controlled_typo_surface") or ex["app_cn"]
            case["user_turn1"] = f"最近用{name}老卡顿转圈真头疼，{dw}{st}到{et}还得用呢。"
        else:
            name = ex.get("controlled_typo_surface") or ex.get("app_mention") or ex.get("app_cn") or "应用"
            ux = ex.get("user_experience_req") or ex.get("initial_experience_req")
            ux_note = "，要求" + "、".join(str(v) for v in ux.values()) if isinstance(ux, dict) else ""
            case["user_turn1"] = f"{dw}{st}到{et}帮我保一下{name}{ux_note}（样本{p['persona_id']}-{idx}）。"

        if case.get("user_simulator_spec"):
            sim = case["user_simulator_spec"]
            confirm_tail = "待Agent给出完整正确的保障方案并请求确认时，回复“确认开启”完成生效。" if sim.get("final_confirmation_required", True) else "无需开启保障，直接收口结束。"
            if sim.get("is_single_turn_ideal") and not sim.get("hidden_slots"):
                sim["reply_rule"] = (
                    f"理想情况首轮不追问参数、直接给出完整保障方案；{confirm_tail}若保守Agent仍冗余追问已知或记忆参数，按{sim['simulator_persona_cn']}策略简短确认已有诉求，绝不新增冲突参数。"
                )
            else:
                sim["reply_rule"] = (
                    f"按{sim['simulator_persona_cn']}策略应答，仅当Agent精准追问时释放隐藏信息：{json.dumps(sim['hidden_slots'], ensure_ascii=False)}；{confirm_tail}"
                )
    return out
