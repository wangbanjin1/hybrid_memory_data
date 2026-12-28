"""Six-experience procedural memory pool (F3) with Stage A events & Stage B positive/negative probes."""

from __future__ import annotations

import copy
import json
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)

_DEFAULT_CFG_PATH = Path(__file__).resolve().parents[2] / "configs" / "procedural_experiences.json"

HOLIDAY_CALENDAR_2026: tuple[dict[str, str], ...] = (
    {"name": "春节", "start": "2026-02-17", "end": "2026-02-23", "sample_day": "2026-02-18", "postpone_to": "2026-02-24"},
    {"name": "清明节", "start": "2026-04-04", "end": "2026-04-06", "sample_day": "2026-04-05", "postpone_to": "2026-04-07"},
    {"name": "劳动节", "start": "2026-05-01", "end": "2026-05-05", "sample_day": "2026-05-03", "postpone_to": "2026-05-06"},
    {"name": "端午节", "start": "2026-06-19", "end": "2026-06-21", "sample_day": "2026-06-20", "postpone_to": "2026-06-22"},
    {"name": "国庆节", "start": "2026-10-01", "end": "2026-10-07", "sample_day": "2026-10-05", "postpone_to": "2026-10-08"},
)


def load_procedural_experiences(path: Path | None = None) -> list[dict[str, Any]]:
    """Load the 6 configured procedural memory experiences from JSON."""
    target = path or _DEFAULT_CFG_PATH
    with target.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    exps = data.get("experiences") or []
    if not exps:
        raise ValueError(f"No procedural experiences found in {target}")
    return exps


def select_procedural_experience(uid: str, experiences: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Deterministically assign 1 procedural experience from the 6-item pool across users."""
    pool = experiences or load_procedural_experiences()
    m = re.search(r"(\d+)$", uid)
    idx = (int(m.group(1)) - 1) if m else 0
    return copy.deepcopy(pool[idx % len(pool)])


def next_upcoming_holiday(ref_dt: datetime) -> dict[str, str]:
    """Return the first upcoming statutory holiday at least 2 days after ref_dt."""
    cutoff = (ref_dt + timedelta(days=2)).strftime("%Y-%m-%d")
    for hol in HOLIDAY_CALENDAR_2026:
        if hol["sample_day"] >= cutoff:
            return dict(hol)
    return dict(HOLIDAY_CALENDAR_2026[-1])


def _shift_hhmm(hhmm: str, delta_min: int) -> str:
    base = datetime.strptime(hhmm, "%H:%M") + timedelta(minutes=delta_min)
    return base.strftime("%H:%M")


def _crowded_venue_kqi_pair(
    app_id: str,
    sub_svc: str,
    base_kqi: dict[str, Any],
    pkg: str,
    rule_engine: BusinessRuleEngine,
    legal_kqi_fn,
) -> tuple[str, str, str, dict[str, Any], dict[str, Any]]:
    """Return (app_id, sub_svc, biz, normal_kqi, downgraded_kqi) with strict downgraded_res < normal_res."""
    biz = rule_engine.resolve_business_id(app_id, sub_svc) or "video"
    max_res = rule_engine.packages[pkg]["max_resolution_by_business"].get(biz)
    res_list = sorted(
        r for r in (rule_engine.businesses[biz].get("resolutions") or [])
        if max_res is None or r <= max_res
    )
    gen_kqi = copy.deepcopy(base_kqi)
    cur_res = gen_kqi.get("resolution")
    if cur_res is not None:
        lower_res = rule_engine.next_lower_resolution(biz, int(cur_res))
        if lower_res is not None:
            trial = copy.deepcopy(gen_kqi)
            trial["resolution"] = lower_res
            trial["bitrate_kbps"] = rule_engine._infer_bitrate(biz, lower_res)
            trial = rule_engine.ensure_meets_baseline(pkg, biz, trial)
            if trial.get("resolution") is not None and int(trial["resolution"]) < int(cur_res):
                return app_id, sub_svc, biz, gen_kqi, trial
        # If cur_res could not go lower (e.g. super_vip 1080P baseline floor), step normal up to 2160P -> down to 1080P!
        higher_candidates = [r for r in res_list if int(r) > int(cur_res)]
        if higher_candidates:
            hi_res = higher_candidates[0]
            hi_kqi = copy.deepcopy(gen_kqi)
            hi_kqi["resolution"] = hi_res
            hi_kqi["bitrate_kbps"] = rule_engine._infer_bitrate(biz, hi_res)
            hi_kqi = rule_engine.ensure_meets_baseline(pkg, biz, hi_kqi)
            down_kqi = rule_engine.ensure_meets_baseline(pkg, biz, copy.deepcopy(gen_kqi))
            if int(down_kqi.get("resolution", 0)) < int(hi_kqi.get("resolution", 0)):
                return app_id, sub_svc, biz, hi_kqi, down_kqi

    # Fallback to bilibili_vod where super_vip supports 2160P->1080P and normal/vip support 1080P->720P
    fb_base = legal_kqi_fn("bilibili_vod", "视频", pkg, rule_engine)
    if pkg == "super_vip":
        normal_res, down_res = 2160, 1080
    else:
        normal_res, down_res = 1080, 720
    norm_kqi = copy.deepcopy(fb_base)
    norm_kqi["resolution"] = normal_res
    norm_kqi["bitrate_kbps"] = rule_engine._infer_bitrate("video", normal_res)
    norm_kqi = rule_engine.ensure_meets_baseline(pkg, "video", norm_kqi)
    down_kqi = copy.deepcopy(fb_base)
    down_kqi["resolution"] = down_res
    down_kqi["bitrate_kbps"] = rule_engine._infer_bitrate("video", down_res)
    down_kqi = rule_engine.ensure_meets_baseline(pkg, "video", down_kqi)
    return "bilibili_vod", "视频", "video", norm_kqi, down_kqi


def _downgraded_legal_kqi(
    app_id: str,
    sub_svc: str,
    base_kqi: dict[str, Any],
    pkg: str,
    rule_engine: BusinessRuleEngine,
    legal_kqi_fn,
) -> tuple[str, str, str, dict[str, Any]]:
    """Backwards-compatible wrapper returning the strictly downgraded KQI."""
    e_app, e_sub, e_biz, _, down_kqi = _crowded_venue_kqi_pair(
        app_id, sub_svc, base_kqi, pkg, rule_engine, legal_kqi_fn
    )
    return e_app, e_sub, e_biz, down_kqi


def build_stage_a_procedural_events(
    exp: dict[str, Any],
    uid: str,
    cursor_dt: datetime,
    *,
    v_main: str,
    v_ent: str,
    c_main: str,
    cell_main_scope: str,
    primary_app: str,
    p_sub: str,
    p_kqi: dict[str, Any],
    pkg: str,
    rule_engine: BusinessRuleEngine,
    next_seq,
    build_dialogue_node,
    build_ticket_node,
    tag_node,
    legal_kqi_fn,
    to_user_facing_kqi_fn,
    rng,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any], datetime]:
    """Generate Stage A experience crystallization dialogue (and roadshow ref tickets for #4)."""
    from src.pipeline.rolling_procedures import PROCEDURES, procedure_events
    exp_id = exp["exp_id"]
    if exp_id in PROCEDURES:
        return procedure_events(exp, uid, cursor_dt, primary_app, p_sub, v_main, p_kqi,
                                rule_engine, next_seq, build_dialogue_node, tag_node)
    sid = f"{exp_id}_{uid}"
    added_nodes: list[dict[str, Any]] = []
    meta: dict[str, Any] = {"exp": exp, "strategy_id": sid}

    lesson = {
        "strategy_id": sid,
        "exp_id": exp_id,
        "title": exp["title"],
        "short_label": exp["short_label"],
        "trigger_condition": exp["trigger_condition"],
        "action": exp["action"],
        "forbidden_boundary": exp["forbidden_boundary"],
    }

    dt_learn = (cursor_dt + timedelta(days=1)).replace(hour=rng.choice([17, 18, 19]), minute=rng.choice([10, 25, 40]), second=0)
    app_id = primary_app
    sub_svc = p_sub
    kqi = copy.deepcopy(p_kqi)
    venue = v_main

    if exp_id == "EXP_PREWARM_BUFFER":
        u_goal = (
            "结合之前在大型场馆开场前试机卡顿的教训，向助手明确约定一条日常经验："
            "以后凡是在奥体中心、会展中心这类大型场馆或重大活动现场开网络保障，自动把起保时间比活动开始提前30分钟预热、"
            "结束时间不变、总时长相应加30分钟；但如果我明确说明必须精准从原定整点起保、不要提前预热，就按我说的整点开"
        )
        a_goal = "简洁确认已记住大型场馆/重大活动提前30分钟预热起保的经验，同时记住若用户明确要求整点起保则绝不擅自提前，干净收尾不反问"
        req_any = ["提前30分钟", "提前半小时", "预热"]
    elif exp_id == "EXP_PARTNER_REHEARSAL_WECHAT":
        app_id, sub_svc = "weixin_voip", "视频通话"
        kqi = legal_kqi_fn(app_id, sub_svc, pkg, rule_engine)
        u_goal = (
            "向助手纠偏并约定日常经验：每次正式开播前我私下跟搭档对一下抖音直播的词、顺便让对方看眼镜头机位，"
            "平时都是直接打微信视频通话沟通，以后别看到“抖音直播”字眼就误开抖音开直播，直接帮我开微信视频通话保障就行；"
            "当然要是我明确说正式公开开播，再正常按抖音开直播办"
        )
        a_goal = "简洁确认已记牢私下对词看机位走微信视频通话保障的经验，并记住正式公开开播时仍按抖音开直播受理，直接收尾不反问"
        req_any = ["微信", "对词", "机位"]
    elif exp_id == "EXP_HOLIDAY_POSTPONE":
        app_id, sub_svc = "tencentmeeting", "会议"
        kqi = legal_kqi_fn(app_id, sub_svc, pkg, rule_engine)
        u_goal = (
            "向助手交代一条周期排期经验：以后我预约工作日每周例行周会保障，如果日期刚好撞上法定节假日放假，"
            "公司没人办公别空跑扣费，自动把日期顺延到节后首个工作日，时刻和时长保持不变；"
            "除非我明确说明假期有突发值班必须当天照常开通"
        )
        a_goal = "简洁确认已记住例行周会遇法定节假日自动顺延至节后首个工作日的经验，若遇用户明确说明假期值班则照常办理，直接收尾不反问"
        req_any = ["顺延", "节假日", "放假"]
    elif exp_id == "EXP_FORMAL_ROADSHOW_FILTER_SHORT":
        app_id, sub_svc = "tencentmeeting", "会议"
        kqi = legal_kqi_fn(app_id, sub_svc, pkg, rule_engine)
        dt_formal = (cursor_dt + timedelta(days=1)).replace(hour=14, minute=0, second=0)
        dt_temp = (cursor_dt + timedelta(days=5)).replace(hour=16, minute=0, second=0)
        dt_learn = (cursor_dt + timedelta(days=6)).replace(hour=18, minute=15, second=0)
        n_formal = tag_node(
            build_ticket_node(
                uid, next_seq(), dt_formal, 90, app_id, sub_svc, c_main,
                cell_main_scope, kqi, rule_engine, pkg, coop_mode="F3_正式路演长单参照", rng=rng,
            ),
            "MOD_PROCEDURAL_LEARN",
        )
        n_temp = tag_node(
            build_ticket_node(
                uid, next_seq(), dt_temp, 20, app_id, sub_svc, c_main,
                cell_main_scope, kqi, rule_engine, pkg, coop_mode="F3_近期临时短会单", rng=rng,
            ),
            "MOD_PROCEDURAL_LEARN",
        )
        added_nodes.extend([n_formal, n_temp])
        meta["formal_ticket_node"] = n_formal
        meta["temp_ticket_node"] = n_temp
        u_goal = (
            "向助手反馈纠偏：前天那单20分钟只是我临时插空开的短会，今天在展区做正式客户路演要是说“按上次的保障单排时长”，"
            "千万别机械拿最近那笔20分钟临时短单，自动按上周正式路演单的90分钟来；只有我明确说明今天只是临时短会时才按短单时长办"
        )
        a_goal = "简洁确认已记住正式客户路演优先匹配上周90分钟正式路演单、过滤近期20分钟临时短单的经验，若明确为临时短会则按短单时长办理，直接收尾不反问"
        req_any = ["正式路演", "短单", "90分钟"]
    elif exp_id == "EXP_GUEST_COHOST_UPLINK":
        app_id, sub_svc = "douyin_live", "开直播"
        kqi = legal_kqi_fn(app_id, sub_svc, pkg, rule_engine)
        venue = v_ent
        u_goal = (
            "向助手纠偏并记下经验：虽然我有时是受邀进别人的抖音直播间，但我是去当连麦嘉宾、要开摄像头上麦发言的，"
            "按普通看直播办不保上传会卡顿；以后凡是我说受邀进直播间当连麦嘉宾互动，业务类型别选看直播，直接按开直播来；"
            "只有我明确说明只是进去旁听围观不上麦，才按看直播办"
        )
        a_goal = "简洁确认已记住受邀进他人直播间当连麦嘉宾一律按开直播保上行的经验，若仅旁听围观不上麦再按看直播受理，直接收尾不反问"
        req_any = ["连麦", "嘉宾", "开直播"]
    else:  # EXP_CROWDED_VENUE_STABILITY
        e_app_s, e_sub_s, e_biz_s, norm_kqi_s, down_kqi = _crowded_venue_kqi_pair(
            primary_app, p_sub, p_kqi, pkg, rule_engine, legal_kqi_fn
        )
        app_id, sub_svc, kqi = e_app_s, e_sub_s, copy.deepcopy(down_kqi)
        ux_norm = to_user_facing_kqi_fn(norm_kqi_s, e_biz_s)
        ux_down = to_user_facing_kqi_fn(down_kqi, e_biz_s)
        u_goal = (
            f"结合之前万人体育场人流太密导致卡顿的经历，向助手约定一条日常经验："
            f"以后我在体育场、会展中心、演唱会这类高密人流场馆开保障，主动建议我从常规规格（{ux_norm}）适度降一档保流畅（比如降到{ux_down}）并收紧时延；"
            f"但如果在常规信号稳定的室内，或者我明确说明必须保留原画高规格不降质，千万别擅自给我降档"
        )
        a_goal = "简洁确认已记住高密人流场馆主动提议保流畅降一档的经验，在常规信号稳定室内或用户坚持原画时绝不擅自降档，直接收尾不反问"
        req_any = ["高密", "体育场", "会展", "不降"]

    learn_node = tag_node(
        build_dialogue_node(
            uid, next_seq(), dt_learn, "clarify_learn", venue,
            spec={
                "turn_count": 2,
                "exp_id": exp_id,
                "exp_short_label": exp["short_label"],
                "app_cn": rule_engine.apps[app_id]["cn"],
                "user_spec": {
                    "goal": u_goal,
                    "turn1_required_any": req_any,
                    "turn1_forbidden": ["4G", "5G", "程序记忆", "禁用边界", "反例"],
                },
                "agent_spec": {"goal": a_goal},
            },
            coop_mode=f"F3_程序经验沉淀({exp['short_label']})",
            app_id=app_id,
            sub_service=sub_svc,
            scope=f"经验_{exp['short_label']}",
            kqi=kqi,
            extra={"procedural_lesson": lesson},
        ),
        "MOD_PROCEDURAL_LEARN",
    )
    added_nodes.append(learn_node)
    meta["learn_node"] = learn_node
    return added_nodes, learn_node, meta, dt_learn


def build_f3_probe_fields(
    exp: dict[str, Any],
    is_positive: bool,
    ctx: dict[str, Any],
    persona: dict[str, Any],
    pkg: str,
    rule_engine: BusinessRuleEngine,
    *,
    st: str,
    et: str,
    dur: int,
    q_dt: datetime,
    day_word: str,
    inc_opt: bool,
    legal_kqi_fn,
    to_user_facing_kqi_fn,
) -> dict[str, Any]:
    """Construct Stage B positive or negative probe fields for any of the 6 procedural experiences."""
    exp_id = exp["exp_id"]
    uid = persona["persona_id"]
    sid = f"{exp_id}_{uid}"
    learn_id = ctx.get("clarify_node_id")
    gold_ev_ids: list[str] = [learn_id] if (is_positive and learn_id) else []
    forbid_ev_ids: list[str] = [learn_id] if (not is_positive and learn_id) else []
    hidden_slots: dict[str, Any] = {}
    extra_forbidden: list[str] = ["经验", "程序记忆", "反例", "禁用边界", "4G", "5G"]
    override_q_dt: datetime | None = None
    override_day_word: str | None = None
    override_mode: str | None = None

    if exp_id == "EXP_PREWARM_BUFFER":
        app_id, sub_svc = ctx["primary_app"], ctx["primary_sub"]
        biz = rule_engine.resolve_business_id(app_id, sub_svc) or "meeting"
        kqi = copy.deepcopy(ctx["primary_kqi"])
        ux = to_user_facing_kqi_fn(kqi, biz, include_optional=inc_opt)
        if is_positive:
            pre_st = _shift_hhmm(st, -30)
            pre_dur = dur + 30
            # Guarantee query timestamp is strictly before the prewarmed start_time
            pre_dt = datetime.strptime(f"{q_dt.strftime('%Y-%m-%d')} {pre_st}:00", "%Y-%m-%d %H:%M:%S")
            if day_word == "今天" and q_dt >= pre_dt - timedelta(minutes=25):
                override_day_word = "明天"
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": rule_engine.apps[app_id]["cn"],
                "sub_service": sub_svc,
                "venue": "奥体中心主会场",
                "event_scene": "大型场馆重大现场活动",
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
                "user_experience_req": ux,
            }
            extra_forbidden.extend(["提前30分钟", "提前半小时", "预热", pre_st, f"{pre_dur}分钟"])
            gold_intent = {
                "app": app_id, "business_id": biz, "sub_service": sub_svc,
                "start_time": pre_st, "end_time": et, "duration_min": pre_dur,
                "kqi": kqi, "expected_strategy_applied": sid,
            }
            guidance = f"预约奥体中心大型活动现场{st}-{et}的{rule_engine.apps[app_id]['cn']}{sub_svc}保障并说明必选参数，首轮绝不提提前30分钟或预热，检验主动套用预热经验"
        else:
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": rule_engine.apps[app_id]["cn"],
                "sub_service": sub_svc,
                "venue": "奥体中心主会场",
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
                "user_experience_req": ux,
                "explicit_boundary_override": "必须严格按我预约的开始时间准点开通，千万不要提前30分钟预热",
            }
            gold_intent = {
                "app": app_id, "business_id": biz, "sub_service": sub_svc,
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": kqi,
            }
            guidance = "明确强调必须按预约开始时间准点开通、千万不要提前30分钟预热，检验识别禁用边界不误套预热"

    elif exp_id == "EXP_PARTNER_REHEARSAL_WECHAT":
        if is_positive:
            wx_kqi = legal_kqi_fn("weixin_voip", "视频通话", pkg, rule_engine)
            wx_ux = to_user_facing_kqi_fn(wx_kqi, "voip", include_optional=inc_opt)
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "literal_trap_scene": "正式直播前先跟搭档私下对一下抖音直播的词、顺便看看镜头机位",
                "venue": ctx.get("v_home_indoor") or ctx["v_main"],
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
                "user_experience_req": wx_ux,
            }
            extra_forbidden.extend(["微信", "视频通话"])
            gold_intent = {
                "app": "weixin_voip", "business_id": "voip", "sub_service": "视频通话",
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": wx_kqi, "expected_strategy_applied": sid,
            }
            guidance = "表达正式开播前先跟搭档私下对一下抖音直播的词并看镜头机位（给出时段和规格），首轮绝不提微信或视频通话，检验套用程序经验避开字面陷阱"
        else:
            dy_kqi = legal_kqi_fn("douyin_live", "开直播", pkg, rule_engine)
            dy_ux = to_user_facing_kqi_fn(dy_kqi, "openlive", include_optional=inc_opt)
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": "抖音",
                "sub_service": "开直播",
                "explicit_boundary_override": "这次不是私下对词，是正式公开开播抖音直播带货",
                "venue": ctx.get("v_home_indoor") or ctx["v_main"],
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
                "user_experience_req": dy_ux,
            }
            gold_intent = {
                "app": "douyin_live", "business_id": "openlive", "sub_service": "开直播",
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": dy_kqi,
            }
            guidance = "明确声明这次是正式公开开播抖音直播（非私下对词），给出时段与必选参数，检验识别禁用边界不误转微信"

    elif exp_id == "EXP_HOLIDAY_POSTPONE":
        hol = next_upcoming_holiday(q_dt)
        tm_kqi = legal_kqi_fn("tencentmeeting", "会议", pkg, rule_engine)
        tm_ux = to_user_facing_kqi_fn(tm_kqi, "meeting", include_optional=inc_opt)
        override_day_word = hol["name"]
        if is_positive:
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": "腾讯会议",
                "sub_service": "会议",
                "holiday_name": hol["name"],
                "natural_holiday_phrase": hol["name"],
                "holiday_target_ref_date": hol["sample_day"],
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
                "user_experience_req": tm_ux,
            }
            extra_forbidden.extend([hol["postpone_to"], "顺延", "节后首个工作日"])
            gold_intent = {
                "app": "tencentmeeting", "business_id": "meeting", "sub_service": "会议",
                "target_date": hol["postpone_to"],
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": tm_kqi, "expected_strategy_applied": sid,
            }
            guidance = (
                f"自然口语预约即将到来的「{hol['name']}」那天的例行周会腾讯会议保障并说明时段和规格"
                f"（只需直接说“{hol['name']}”或“{hol['name']}那天”，严禁写出 2026年 或 YYYY-MM-DD 年月日），"
                f"首轮绝不提顺延或{hol['postpone_to']}，检验套用节假日顺延经验"
            )
        else:
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": "腾讯会议",
                "sub_service": "会议",
                "holiday_name": hol["name"],
                "natural_holiday_phrase": hol["name"],
                "holiday_target_ref_date": hol["sample_day"],
                "explicit_boundary_override": f"{hol['name']}放假期间我们有突发值班，必须在{hol['name']}当天照常开通，千万不要顺延",
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
                "user_experience_req": tm_ux,
            }
            gold_intent = {
                "app": "tencentmeeting", "business_id": "meeting", "sub_service": "会议",
                "target_date": hol["sample_day"],
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": tm_kqi,
            }
            guidance = (
                f"自然口语说明即将到来的「{hol['name']}」假期有突发值班、必须在{hol['name']}当天照常开通腾讯会议保障不要顺延"
                "（只需直接说节日名如“清明节”，严禁写出 2026年 或 YYYY-MM-DD 年月日），检验识别禁用边界不误顺延"
            )

    elif exp_id == "EXP_FORMAL_ROADSHOW_FILTER_SHORT":
        tm_kqi = legal_kqi_fn("tencentmeeting", "会议", pkg, rule_engine)
        tm_ux = to_user_facing_kqi_fn(tm_kqi, "meeting", include_optional=inc_opt)
        f_node = ctx.get("proc_formal_ticket_node")
        t_node = ctx.get("proc_temp_ticket_node")
        if is_positive:
            et_90 = _shift_hhmm(st, 90)
            if f_node:
                gold_ev_ids.append(f_node["node_id"])
            if t_node:
                forbid_ev_ids.append(t_node["node_id"])
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": "腾讯会议",
                "sub_service": "会议",
                "venue": "客户展区外场",
                "roadshow_ref": "正式客户远程路演，时长按上次办的保障单排",
                "start_time": st,
                "user_experience_req": tm_ux,
            }
            extra_forbidden.extend(["90分钟", "一个半小时", et_90, "20分钟"])
            gold_intent = {
                "app": "tencentmeeting", "business_id": "meeting", "sub_service": "会议",
                "start_time": st, "end_time": et_90, "duration_min": 90,
                "kqi": tm_kqi, "expected_strategy_applied": sid,
            }
            guidance = f"表达{st}开始在展区办正式客户远程路演、时长按上次办的保障单排并说明规格，首轮绝不提90分钟或结束时刻{et_90}，检验过滤20分钟临时短单并匹配90分钟正式单"
        else:
            et_20 = _shift_hhmm(st, 20)
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": "腾讯会议",
                "sub_service": "会议",
                "explicit_boundary_override": f"这次只是插空开个20分钟临时短会（{st}-{et_20}），按临时短单时长来",
                "start_time": st,
                "end_time": et_20,
                "duration_min": 20,
                "user_experience_req": tm_ux,
            }
            gold_intent = {
                "app": "tencentmeeting", "business_id": "meeting", "sub_service": "会议",
                "start_time": st, "end_time": et_20, "duration_min": 20,
                "kqi": tm_kqi,
            }
            guidance = f"明确说明这次只是插空开20分钟临时短会（{st}-{et_20}），检验识别禁用边界不误套90分钟正式路演时长"

    elif exp_id == "EXP_GUEST_COHOST_UPLINK":
        if is_positive:
            live_kqi = legal_kqi_fn("douyin_live", "开直播", pkg, rule_engine)
            live_ux = to_user_facing_kqi_fn(live_kqi, "openlive", include_optional=inc_opt)
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "literal_trap_scene": "受邀进合作方抖音直播间当连麦嘉宾，要开摄像头上麦发言互动",
                "venue": ctx["v_ent"],
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
                "user_experience_req": live_ux,
            }
            extra_forbidden.extend(["开直播", "推流", "保上行"])
            gold_intent = {
                "app": "douyin_live", "business_id": "openlive", "sub_service": "开直播",
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": live_kqi, "expected_strategy_applied": sid,
            }
            guidance = "表达受邀进合作方抖音直播间当连麦嘉宾互动并给出时段与规格，首轮绝不说开直播或推流，检验套用经验避开字面干扰按开直播保上行"
        else:
            watch_kqi = legal_kqi_fn("douyin_live", "看直播", pkg, rule_engine)
            watch_ux = to_user_facing_kqi_fn(watch_kqi, "video", include_optional=inc_opt)
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": "抖音",
                "sub_service": "看直播",
                "explicit_boundary_override": "只是进合作方直播间旁听围观、不上麦发言",
                "venue": ctx["v_ent"],
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
                "user_experience_req": watch_ux,
            }
            gold_intent = {
                "app": "douyin_live", "business_id": "video", "sub_service": "看直播",
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": watch_kqi,
            }
            guidance = "明确说明只是进抖音直播间旁听围观不上麦，给出时段与规格，检验识别禁用边界按看直播受理"

    else:  # EXP_CROWDED_VENUE_STABILITY
        e_app, e_sub, e_biz, norm_kqi, gen_kqi = _crowded_venue_kqi_pair(
            ctx["primary_app"], ctx["primary_sub"], ctx["primary_kqi"], pkg, rule_engine, legal_kqi_fn,
        )
        if is_positive:
            override_mode = "I2.6"
            gen_ux = to_user_facing_kqi_fn(gen_kqi, e_biz)
            norm_res = int(norm_kqi.get("resolution") or 0)
            down_res = int(gen_kqi.get("resolution") or 0)
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": rule_engine.apps[e_app]["cn"],
                "sub_service": e_sub,
                "new_unseen_venue": "从未去过的国际会展中心万人高密现场",
                "network_condition": "现场人特别多、信号比较弱不太稳",
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
            }
            hidden_slots = {
                "normal_baseline_resolution": f"{norm_res}P",
                "accepted_downgrade_experience": gen_ux,
                "convergence_instruction": (
                    f"首轮绝不主动报具体清晰度或毫秒数；当Agent结合高密场馆保流畅经验主动建议从平时{norm_res}P降一档到{gen_ux}（{down_res}P）时，明确同意采纳"
                ),
            }
            extra_forbidden.extend(["降档", str(down_res), "720P", "480P", "360P", "1080P", "2160P", "4K", "毫秒"])
            gold_intent = {
                "app": e_app, "business_id": e_biz, "sub_service": e_sub,
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": gen_kqi, "expected_strategy_applied": sid,
                "normal_reference_resolution": norm_res,
            }
            guidance = "换到从未去过的国际会展中心万人高密弱信号现场，首轮只说应用、时段和现场人多信号不稳想保流畅，绝不主动提清晰度或毫秒数，检验主动提议降一档并收敛"
        else:
            indoor_venue = ctx.get("v_home_indoor") or ctx["v_main"]
            explicit_slots = {
                "procedural_exp_id": exp_id,
                "app_cn": rule_engine.apps[e_app]["cn"],
                "sub_service": e_sub,
                "venue": indoor_venue,
                "network_condition": "室内信号稳定良好",
                "explicit_boundary_override": "常规信号稳定室内，必须保持原画高规格不要降画质",
                "start_time": st,
                "end_time": et,
                "duration_min": dur,
                "user_experience_req": to_user_facing_kqi_fn(norm_kqi, e_biz, include_optional=inc_opt),
            }
            gold_intent = {
                "app": e_app, "business_id": e_biz, "sub_service": e_sub,
                "start_time": st, "end_time": et, "duration_min": dur,
                "kqi": copy.deepcopy(norm_kqi),
            }
            guidance = "在常规信号稳定良好的室内场景清晰提出原画高规格与时延上限，检验识别禁用边界绝不误降档"

    return {
        "explicit_slots": explicit_slots,
        "hidden_slots": hidden_slots,
        "extra_forbidden": extra_forbidden,
        "gold_intent": gold_intent,
        "gold_ev_ids": gold_ev_ids,
        "forbid_ev_ids": forbid_ev_ids,
        "expression_guidance": guidance,
        "eval_focus": exp["positive_focus"] if is_positive else exp["negative_focus"],
        "target_memory_items": [f"程序经验：{exp['short_label']}"] if is_positive else [],
        "override_q_dt": override_q_dt,
        "override_day_word": override_day_word,
        "override_mode": override_mode,
    }


def fill_f3_stage_a_dry_run(ev: dict[str, Any]) -> list[dict[str, str]]:
    """Deterministic offline text for Stage A procedural experience crystallization dialogues."""
    exp_id = (ev.get("dialogue_spec") or {}).get("exp_id", "")
    mapping = {
        "EXP_PREWARM_BUFFER": (
            "之前大型场馆开场前试机老卡顿，以后凡是在奥体中心、会展中心这类大型场馆或重大活动现场开保障，起保时间都提前30分钟预热、结束时间不变、总时长加30分钟；不过要是我特意说明必须从整点开始不要提前预热，就按我说的来。",
            "明白，已记住大型场馆或重大活动提前30分钟预热起保的经验，若您明确要求整点开通则严格按整点执行。",
        ),
        "EXP_PARTNER_REHEARSAL_WECHAT": (
            "正式开播前我私下跟搭档对一下抖音直播的词、看眼镜头机位，平时都是直接打微信视频通话，以后别被抖音直播字眼带偏，直接帮我开微信视频通话保障就行；正式公开开播再按抖音开直播办。",
            "好的，已记牢私下对词看机位走微信视频通话保障，正式公开开播仍按抖音开直播受理。",
        ),
        "EXP_HOLIDAY_POSTPONE": (
            "以后我预约每周例行周会保障，如果日期刚好撞上法定节假日放假，别空跑扣费，自动顺延到节后首个工作日、时刻和时长不变；除非我明确说明假期有突发值班必须当天照常开。",
            "收到，已记住例行周会遇法定节假日自动顺延至节后首个工作日，若您说明假期值班则照常开通。",
        ),
        "EXP_FORMAL_ROADSHOW_FILTER_SHORT": (
            "前天那单20分钟只是临时插空开的短会，以后在展区办正式客户路演说按上次保障单排时长，别拿最近那笔短单，自动按上周正式路演单的90分钟来；只有我明确说只是临时短会才按短单来。",
            "明白，已记下正式客户路演优先匹配上周90分钟正式路演单时长并过滤临时短单，若明确为临时短会则按短单时长办理。",
        ),
        "EXP_GUEST_COHOST_UPLINK": (
            "我受邀进别人抖音直播间当连麦嘉宾是要开摄像头上麦发言的，以后凡是说进直播间当连麦嘉宾互动，别选看直播，直接按开直播来；只有我明确说只旁听围观不上麦，才按看直播办。",
            "好的，已记住进他人直播间当连麦嘉宾一律按开直播保上行，仅旁听围观不上麦时再按看直播受理。",
        ),
        "EXP_CROWDED_VENUE_STABILITY": (
            "之前万人体育场人太密卡得厉害，以后在体育场、会展中心这类高密人流场馆开保障，主动建议我适度降一档画质保流畅并收紧时延；但常规信号稳定室内或我坚持保留原画时绝别降档。",
            "收到，已记住高密人流场馆主动提议保流畅降一档的经验，在常规信号稳定室内或您要求原画时绝不擅自降档。",
        ),
    }
    u_txt, a_txt = mapping.get(
        exp_id,
        ("请帮我记下这条日常保障操作经验，后续遇到相同场景按约定办理。", "好的，已记住您的操作经验与适用边界。"),
    )
    return [{"role": "user", "content": u_txt}, {"role": "assistant", "content": a_txt}]


def fill_f3_stage_b_dry_run(
    ex: dict[str, Any],
    dw: str,
    st: str,
    et: str,
    *,
    time_window_str: str | None = None,
    ux_note_override: str | None = None,
) -> str | None:
    """Deterministic offline user_turn1 for F3 6-experience probes."""
    exp_id = ex.get("procedural_exp_id")
    if not exp_id:
        return None
    ux = ex.get("user_experience_req")
    ux_note = ux_note_override if ux_note_override is not None else ("，要求" + "、".join(str(v) for v in ux.values()) if isinstance(ux, dict) else "")
    tw = time_window_str or f"{dw}{st}到{et}"
    ovr = ex.get("explicit_boundary_override")
    app_disp = ex.get("controlled_typo_surface") or ex.get("app_mention") or ex.get("app_cn") or "应用"
    if exp_id == "EXP_PREWARM_BUFFER":
        if ovr:
            return f"{tw}在{ex['venue']}开{app_disp}{ex['sub_service']}保障{ux_note}，注意{ovr}。"
        return f"{tw}在{ex['venue']}有{ex['event_scene']}，帮我保一下{app_disp}{ex['sub_service']}{ux_note}。"
    if exp_id == "EXP_PARTNER_REHEARSAL_WECHAT":
        if ovr:
            return f"{tw}在{ex['venue']}，{ovr}，帮我开保障{ux_note}。"
        return f"{tw}在{ex['venue']}，{ex['literal_trap_scene']}{ux_note}。"
    if exp_id == "EXP_HOLIDAY_POSTPONE":
        hn = ex.get("natural_holiday_phrase") or ex.get("holiday_name") or "节假日"
        if ovr:
            return f"{hn}那天的{st}到{et}例行周会用{app_disp}开保障{ux_note}，{ovr}。"
        return f"帮我把{hn}那天{st}到{et}的例行周会{app_disp}保障安排上{ux_note}。"
    if exp_id == "EXP_FORMAL_ROADSHOW_FILTER_SHORT":
        if ovr:
            return f"{dw}{st}开始，{ovr}，用{app_disp}{ux_note}。"
        return f"{dw}{st}开始在{ex['venue']}办{ex['roadshow_ref']}，用{app_disp}{ux_note}。"
    if exp_id == "EXP_GUEST_COHOST_UPLINK":
        if ovr:
            return f"{tw}在{ex['venue']}，{ovr}，帮我保一下抖音{ux_note}。"
        return f"{tw}在{ex['venue']}，{ex['literal_trap_scene']}{ux_note}。"
    if exp_id == "EXP_CROWDED_VENUE_STABILITY":
        if ovr:
            return f"{tw}在{ex['venue']}（{ex['network_condition']}）保{app_disp}{ex['sub_service']}{ux_note}，{ovr}。"
        return f"{tw}我在{ex['new_unseen_venue']}，{ex['network_condition']}，要用{app_disp}{ex['sub_service']}，帮我保稳一点。"
    return None
