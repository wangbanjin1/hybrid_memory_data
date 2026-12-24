"""Five-stage hierarchical tree-structured assessment sample planner.

Architecture (all stages driven by factor combinations, unified_matcher, and planner.solve):
  Stage 1: Storyline skeleton & hard feasibility pre-check (initial memory = zero)
  Stage 2: Track business scenes & candidate request feature combinations (no hardcoded task IDs)
  Stage 3: Real task matching (unified_matcher) & capacity/coverage-aware selection (planner.solve)
  Stage 4: Periodic-faithful historical event orchestration & unified-threshold memory truth derivation
  Stage 5: Request construction (with full 5-slot P1..P5 & multi-business objects) & strict back-validation
"""

from __future__ import annotations

import calendar
import copy
import hashlib
import json
import logging
import random
from collections import Counter
from datetime import date
from typing import Any

from .factors import CONFIG, TASKS
from .planner import budget, key_for, matches, solve, thresholds
from .task_registry import TASK_META, relations_for
from .unified_matcher import match_features
from .scene_routes import ASSURANCE, bind_scene, validate_scene

logger = logging.getLogger(__name__)

DOMAINS: dict[str, dict[str, str]] = CONFIG["domains"]

_PERIOD_STEP_DAYS: dict[str, int] = {"日": 1, "周": 7, "月": None}

_TRACK_TEMPLATES: list[dict[str, str]] = [
    {
        "app": "tencentmeeting",
        "app_cn": "腾讯会议",
        "sub": "会议",
        "param": "分辨率 1080P",
        "alt_param": "分辨率 720P",
    },
    {
        "app": "douyin",
        "app_cn": "抖音",
        "sub": "开直播",
        "param": "上行码率 8Mbps",
        "alt_param": "上行码率 4Mbps",
    },
    {
        "app": "wangzherongyao",
        "app_cn": "王者荣耀",
        "sub": "游戏",
        "param": "往返时延 ≤30ms",
        "alt_param": "往返时延 ≤50ms",
    },
    {
        "app": "weixin",
        "app_cn": "微信",
        "sub": "视频通话",
        "param": "分辨率 720P",
        "alt_param": "分辨率 480P",
    },
    {
        "app": "bilibili",
        "app_cn": "哔哩哔哩",
        "sub": "视频",
        "param": "分辨率 1080P",
        "alt_param": "分辨率 720P",
    },
    {
        "app": "baidu_netdisk",
        "app_cn": "百度网盘",
        "sub": "大文件传输",
        "param": "下行码率 20Mbps",
        "alt_param": "下行码率 10Mbps",
    },
]

_EVAL_SCENARIO_BY_TASK: dict[str, str] = {
    "F1_POS_QUALITY_FILTER": "正确复用",
    "F1_POS_TIME_SHIFT": "正确复用",
    "F1_POS_SUB_APP": "正确复用",
    "F1_POS_VENUE_REF": "正确复用",
    "F1_NEG_SAME_DAY_AMBIGUOUS": "依据不足与澄清",
    "F1_NEG_UNEXECUTED_OR_PARALLEL_GUARD": "显式覆盖与防误用",
    "F2_POS_ALIAS_SCOPED": "正确复用",
    "F2_POS_MULTI_SCENE_ISOLATION": "正确复用",
    "F2_POS_PERIODIC_RESTORE": "正确复用",
    "F2_NEG_COLD_START": "依据不足与澄清",
    "F2_NEG_EXPLICIT_OVERRIDE": "显式覆盖与防误用",
    "F3_RESOURCE_ROUTE": "正确复用",
    "F3_STOP_OLD": "显式覆盖与防误用",
    "I2_POS_CLARIFY_MISSING": "依据不足与澄清",
}


def _eval_scenario(task_id: str) -> str:
    if task_id in _EVAL_SCENARIO_BY_TASK:
        return _EVAL_SCENARIO_BY_TASK[task_id]
    if task_id.startswith(("M1_", "M2_")):
        return "过程状态核查"
    if task_id.startswith(("F3_POS_", "E4_POS_")):
        return "正确复用"
    if task_id.startswith(("F3_NEG_", "E4_NEG_")):
        return "显式覆盖与防误用"
    return "独立意图闭环"


def _pick_template(
    rng: random.Random,
    *,
    preferred_app: str | None = None,
    exclude_apps: set[str] | None = None,
) -> dict[str, str]:
    exclude = set(exclude_apps or set())
    if preferred_app:
        for t in _TRACK_TEMPLATES:
            if t["app"] == preferred_app:
                if preferred_app in exclude:
                    raise ValueError(f"应用 {preferred_app} 与业务线隔离条件冲突")
                return dict(t)
        raise ValueError(f"不支持的应用模板 {preferred_app}")
    pool = [t for t in _TRACK_TEMPLATES if t["app"] not in exclude] or list(_TRACK_TEMPLATES)
    return dict(rng.choice(pool))


def _calendar_offsets(period, count, anchor, latest):
    """Backwards from D. Month-end clipping always uses the original anchor day."""
    if period != "月":
        step = _PERIOD_STEP_DAYS.get(period, 1)
        return [latest + step * i for i in reversed(range(count))]
    offsets = []
    for i in range(1, count + 1):
        year, month = divmod(anchor.year * 12 + anchor.month - 1 - i, 12)
        end = calendar.monthrange(year, month + 1)[1]
        offsets.append((anchor - date(year, month + 1, min(anchor.day, end))).days)
    return offsets[::-1]


def _threshold_for_track(period: str, limits: dict[str, Any]) -> tuple[int, str]:
    """Unified preference formation threshold rule shared by BOTH main and side tracks."""
    if period in _PERIOD_STEP_DAYS:
        return int(limits["C"]), f"周期偏好门槛 C={limits['C']}"
    return int(limits["H"]), f"稳定高频门槛 H={limits['H']}"


def _five_slot_expression(f: dict[str, Any]) -> dict[str, str]:
    """Render complete 5-slot (P1..P5) intent expression with code + Chinese label."""
    slot_names = {
        "P1": "话语铺垫",
        "P2": "诉求主干",
        "P3": "信息呈现",
        "P4": "句式修饰",
        "P5": "节奏噪声",
    }
    out: dict[str, str] = {}
    for code_key, cn_key in slot_names.items():
        val = f.get(code_key, f"{code_key}_000")
        label = DOMAINS.get(code_key, {}).get(val, "不适用" if val == "P3_000" else val)
        out[cn_key] = f"{label}（{val}）" if label != val else label
    return out


def _make_business_objects(
    tpls: list[tuple[dict[str, str], str]],
    *,
    venue: str = "常规场所",
) -> list[dict[str, str]]:
    return [
        {
            "应用标识": tpl["app"],
            "大场景": tpl.get("大场景", ASSURANCE),
            "目标业务": f"{tpl['app_cn']} · {tpl['sub']}",
            "子业务类型": tpl["sub"],
            "体验参数": param,
            "场景上下文": venue,
        }
        for tpl, param in tpls
    ]


def _make_business_scene(
    tpls: list[tuple[dict[str, str], str]],
    *,
    time_desc: str = "单时段 · 当日",
    period_desc: str = "单次",
    venue: str = "常规场所",
    cross_combo: str = "单业务单时段",
    time_shift: str | None = None,
) -> dict[str, Any]:
    objs = _make_business_objects(tpls, venue=venue)
    if time_shift:
        for obj in objs:
            obj["路由条件"] = {"时间方式": "相对调整", "时间参考基准": "历史事件", "时间调整方式": time_shift}
    window = {"时段与跨度": time_desc, "保障周期": period_desc}
    planned = bind_scene(objs, window, "多业务共享时间" in cross_combo)
    return {
        "任务规划": planned,
        "业务对象": {
            "业务数量": "多业务" if len(objs) >= 2 else "单业务",
            "业务对象列表": objs,
            "目标业务": " + ".join(o["目标业务"] for o in objs),
            "应用标识": objs[0]["应用标识"],
            "子业务类型": objs[0]["子业务类型"],
            "场景上下文": venue,
        },
        "保障时间": window,
        "体验参数": {
            "目标配置": "；".join(f"{o['目标业务']}={o['体验参数']}" for o in objs)
            if len(objs) >= 2
            else objs[0]["体验参数"],
            "合法性": "合法",
        },
        "跨要素组合关系": cross_combo,
    }


def _make_interaction(mode_code: str, turns: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "交互轮数": "单轮" if len(turns) == 1 else ("双轮" if len(turns) == 2 else "三轮及以上"),
        "交互模式": DOMAINS.get("交互模式", {}).get(mode_code, mode_code),
        "模式编码": mode_code,
        "轮次明细": turns,
    }


def _make_turn(
    round_no: int, action: str, f_turn: dict[str, Any], note: str = ""
) -> dict[str, Any]:
    return {
        "轮次": f"第{round_no}轮",
        "单轮交互行为": action,
        "五槽位表达": _five_slot_expression(f_turn),
        "说明": note,
    }


def history_session(mode="I1.1", expressions=None):
    """Build one autonomous choice; only the final turn supplies the full parameters."""
    if mode not in ("I1.1", "I2.1"):
        raise ValueError("自主选择只支持直接提出或澄清补参")
    count = 1 if mode == "I1.1" else 2
    if expressions is None:
        expressions = [{} for _ in range(count)]
    if not isinstance(expressions, list) or len(expressions) != count:
        raise ValueError("逐轮表达数量必须与会话轮数一致")
    turns = []
    for i, style in enumerate(expressions, 1):
        missing = i < count
        f = {"P1": "P1_000", "P2": "P2_002", "P3": "P3_027" if missing else "P3_003",
             "P4": "P4_000", "P5": "P5_000"}
        f.update(_turn_style(style, i))
        turns.append(_make_turn(i, "提出需求" if i == 1 else "补充信息", f,
                                "缺少体验参数，需追问" if missing else "用户自主指定配置"))
    return _make_interaction(mode, turns)


def _turn_style(style, turn):
    allowed = {"P4": {"P4_000", "P4_004", "P4_005"}}
    if turn == 1:
        allowed["P1"] = {"P1_000", "P1_003", "P1_004"}
    if not isinstance(style, dict) or any(
        k not in allowed or v not in allowed[k] for k, v in style.items()
    ):
        raise ValueError(f"第{turn}轮表达不适用，不能改写任务语义")
    return style


def _assign_sessions(events, settings):
    """Address each execution by track and local ordinal, never by global sequence."""
    remaining = dict(settings)
    ordinal = Counter()
    for e in events:
        if e["event_type"] not in ("主线自主选择执行", "支线独立场景执行"):
            continue
        track = e["track_id"]
        ordinal[track] += 1
        key = f"{track}:{ordinal[track]}"
        if key not in remaining:
            continue
        if e["interaction"] is None:
            raise ValueError(f"{key} 仅有单据，不能配置会话")
        config = remaining.pop(key)
        if not isinstance(config, dict) or set(config) - {"mode", "expressions"}:
            raise ValueError(f"{key} 会话配置无效")
        e["interaction"] = history_session(**config)
    if remaining:
        raise ValueError(f"会话找不到对应历史事件 {list(remaining)}")


def stage1_storyline_skeleton(
    spec: dict[str, Any],
    profile: dict[str, Any],
    capacity: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Stage 1: Build global storyline skeleton & enforce hard feasibility constraints (never silently stretch)."""
    cfg = dict(spec.get("storyline") or {})
    limits = thresholds(profile)
    has_history = (
        cfg.get("history_scope", "已有") != "空白" and cfg.get("history_events_mode", 1) != 0
    )
    has_side = has_history and bool(cfg.get("has_side_track", True))
    has_noise = has_history and bool(cfg.get("has_noise_track", True))
    period = cfg.get("period", "周").removeprefix("按") if has_history else "无固定周期"
    side_period = cfg.get("side_period", "周").removeprefix("按") if has_side else "无固定周期"
    main_repeats = int(cfg.get("main_repeats", limits["H"])) if has_history else 0
    side_repeats = int(cfg.get("side_repeats", limits["C"])) if has_side else 0
    change_mode = (
        cfg.get(
            "change_mode",
            "明确修改"
            if cfg.get("evolution", "限期临时变更后到期回退").startswith("限期")
            else "保持",
        )
        if has_history
        else "保持"
    )
    change_term = cfg.get("change_term", "限期") if change_mode != "保持" else ""
    span_days_cfg = int(cfg.get("span_days", capacity["days"])) if has_history else 0

    feasibility_errors: list[str] = []
    reference = date.fromisoformat(cfg.get("reference_date", "2026-01-15"))
    ttl = max(2, int(profile.get("min_ttl_days", 4))) if change_term == "限期" else 0
    reserved_days = ttl + 2 if ttl else (2 if change_term else 1)
    total = main_repeats + side_repeats + int(has_noise) + int(bool(change_term))
    dates = {}
    if spec.get("requests") or spec.get("events"):
        feasibility_errors.append(
            "旧版 requests/events 参数已停用，请使用 candidate_request_slots 与 storyline"
        )
    if limits["C"] < 2:
        feasibility_errors.append("周期门槛至少为2")
    if has_history:
        if has_side and (
            cfg.get("cross_biz_rel", "不同业务") != "不同业务"
            or cfg.get("scene_link", "独立") != "独立"
        ):
            feasibility_errors.append("当前仅支持独立的不同业务线")
        if cfg.get("noise_anomaly", "短单") != "短单" and has_noise:
            feasibility_errors.append("当前干扰线仅支持短单，不能替换其他异常")
        if has_noise and cfg.get("evidence_source") == "仅对话":
            feasibility_errors.append("仅对话与短单干扰冲突")
        if change_term and cfg.get("change_scope", "单一场景") != "单一场景":
            feasibility_errors.append("当前仅支持单一场景修改")
        if total > capacity["events"]:
            feasibility_errors.append(f"历史事件数超限：至少 {total} 条，容量 {capacity['events']}")
        if change_mode not in ("明确修改", "保持") or change_term not in ("限期", "长期", ""):
            feasibility_errors.append("未支持的偏好演进方式或变更期限")
        if cfg.get("evidence_source", "对话与单据") not in ("仅单据", "仅对话", "对话与单据"):
            feasibility_errors.append("不支持的证据来源")
        if cfg.get("evidence_source") == "仅单据" and change_term:
            feasibility_errors.append("仅单据无法证明用户明确修改偏好")
        if change_term and main_repeats < min(_threshold_for_track(period, limits)[0], limits["H"]):
            feasibility_errors.append("变更前缺少有效偏好基线")
        for role, unit, n in [("主线", period, main_repeats)] + (
            [("支线", side_period, side_repeats)] if has_side else []
        ):
            if unit not in (*_PERIOD_STEP_DAYS, "无固定周期") or n < 1:
                feasibility_errors.append(f"{role}周期或重复次数无效")
                continue
            latest = max(reserved_days, _PERIOD_STEP_DAYS.get(unit) or 1)
            dates[role] = (
                _calendar_offsets(unit, n, reference, latest) if n <= capacity["events"] else []
            )
            if dates[role] and dates[role][-1] < reserved_days:
                feasibility_errors.append("最后一个月度事件之后无法容纳变更期限")
        req_span = max([reserved_days] + [d for days in dates.values() for d in days])
        if span_days_cfg > capacity["days"]:
            feasibility_errors.append(
                f"配置跨度 {span_days_cfg} 天超出容量上限 {capacity['days']} 天"
            )
        if span_days_cfg < req_span:
            feasibility_errors.append(
                f"历史跨度不足：周期={period}、主线重复={main_repeats} 次（含演进）至少需要 {req_span} 天，当前仅 {span_days_cfg} 天"
            )
        if (
            period in _PERIOD_STEP_DAYS
            and cfg.get("require_periodic_habit")
            and main_repeats < limits["C"]
        ):
            feasibility_errors.append(
                f"周期重复次数不足：形成周期偏好至少需要 C={limits['C']} 次，当前仅 {main_repeats} 次"
            )
    else:
        req_span = 0

    skeleton = {
        "初始记忆状态": "零（空记忆库，全部历史从零构造）",
        "用户活跃度": profile.get("activity", "medium"),
        "达标门槛": {"周期偏好门槛C": limits["C"], "稳定高频门槛H": limits["H"]},
        "时间轴": {
            "是否构造历史": "构造历史事件" if has_history else "0 历史事件（跳过历史编排）",
            "历史范围": "已有" if has_history else "空白",
            "规划跨度天数": span_days_cfg,
            "最低所需跨度天数": req_span,
            "参考日期": reference.isoformat(),
            "各线历史日偏移": dates,
            "实排事件预算": total,
            "临时生效天数": ttl,
            "背景事件分布": cfg.get("distribution", "均匀分布") if has_history else "无",
        },
        "历史业务线结构": {
            "包含主线": has_history,
            "包含支线": has_side,
            "包含干扰线": has_noise,
        },
        "事件关系": {
            "跨事件业务关系": cfg.get("cross_biz_rel", "不同业务") if has_history else "无",
            "场景排布方式": cfg.get("layout_mode", "交替出现") if has_history else "无",
            "业务场景关联": cfg.get("scene_link", "独立") if has_history else "无",
            "主线周期粒度": period,
            "主线有效重复次数": main_repeats,
            "支线周期粒度": side_period,
            "支线有效重复次数": side_repeats,
        },
        "状态演进": {
            "偏好变化方式": change_mode,
            "变更期限": change_term or "无",
            "变更影响范围": cfg.get("change_scope", "单一场景") if change_mode != "保持" else "无",
            "偏好适用范围": cfg.get("pref_scope", "时段与地点组合") if has_history else "无",
            "历史异常": cfg.get("noise_anomaly", "短单") if has_noise else "无",
            "事件证据来源": cfg.get("evidence_source", "对话与单据") if has_history else "无",
        },
    }
    return skeleton, feasibility_errors


def stage2_build_track_scenes_and_candidates(
    rng: random.Random,
    storyline: dict[str, Any],
    spec: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Stage 2: Assign independent Business Scenes per track and build feature candidates (ZERO hardcoded task_ids)."""
    tcfg = dict(spec.get("tracks") or {})
    has_history = storyline["时间轴"]["历史范围"] == "已有"
    tracks: list[dict[str, Any]] = []
    used_apps: set[str] = set()

    if has_history:
        main_tpl = _pick_template(rng, preferred_app=tcfg.get("main_app"))
        used_apps.add(main_tpl["app"])
        tracks.append(
            {
                "track_id": "TRACK_MAIN",
                "role": "主线",
                "period": storyline["事件关系"]["主线周期粒度"],
                "repeats": storyline["事件关系"]["主线有效重复次数"],
                "purpose": "主线偏好形成与状态演进",
                "template": main_tpl,
                "business_scene": _make_business_scene(
                    [(main_tpl, main_tpl["param"])],
                    period_desc=storyline["事件关系"]["主线周期粒度"],
                    venue=tcfg.get("main_venue", "办公会议室"),
                ),
            }
        )
        if storyline["历史业务线结构"]["包含支线"]:
            side_tpl = _pick_template(
                rng, preferred_app=tcfg.get("side_app"), exclude_apps=used_apps
            )
            used_apps.add(side_tpl["app"])
            tracks.append(
                {
                    "track_id": "TRACK_SIDE",
                    "role": "支线",
                    "period": storyline["事件关系"]["支线周期粒度"],
                    "repeats": storyline["事件关系"]["支线有效重复次数"],
                    "purpose": "独立场景偏好基线，与主线隔离保持",
                    "template": side_tpl,
                    "business_scene": _make_business_scene(
                        [(side_tpl, side_tpl["param"])],
                        period_desc=storyline["事件关系"]["支线周期粒度"],
                        venue=tcfg.get("side_venue", "居家直播间"),
                    ),
                }
            )
        if storyline["历史业务线结构"]["包含干扰线"]:
            noise_tpl = _pick_template(
                rng, preferred_app=tcfg.get("noise_app"), exclude_apps=used_apps
            )
            used_apps.add(noise_tpl["app"])
            tracks.append(
                {
                    "track_id": "TRACK_NOISE",
                    "role": "干扰线",
                    "period": "无固定周期",
                    "repeats": 1,
                    "purpose": "异常短单或未执行纯咨询防误写",
                    "template": noise_tpl,
                    "business_scene": _make_business_scene(
                        [(noise_tpl, noise_tpl["param"])],
                        period_desc="单次",
                        venue="随机场所",
                    ),
                }
            )

    # Optional feedback belongs to a real execution on this timeline. No preloaded memory.
    for tr in tracks:
        venue = tr["business_scene"]["业务对象"]["场景上下文"]
        tr["prewarm_feedback"] = (
            tr["role"] != "干扰线"
            and tr["template"]["sub"] == "开直播"
            and "大型场馆" in venue
            and storyline["状态演进"]["事件证据来源"] == "对话与单据"
            and tcfg.get("live_feedback") == "提前30分钟预热有效"
        )
    track_by_role = {t["role"]: t for t in tracks}
    base_story_f: dict[str, Any] = {
        "历史范围": storyline["时间轴"]["历史范围"],
        "事件证据来源": storyline["状态演进"]["事件证据来源"],
        "事件执行状态": "已结束",
        "配置选择方式": "用户自主选择",
        "重复关系": "同配置",
        "周期粒度": storyline["事件关系"]["主线周期粒度"],
        "有效重复次数": storyline["事件关系"]["主线有效重复次数"],
        "偏好变化方式": storyline["状态演进"]["偏好变化方式"],
        "变更期限": storyline["状态演进"]["变更期限"],
        "变更影响范围": storyline["状态演进"]["变更影响范围"],
        "偏好适用范围": storyline["状态演进"]["偏好适用范围"],
        "历史异常": storyline["状态演进"]["历史异常"],
        "业务合法性": "白名单内",
        "参数合法性": "合法",
        "时间合法性": "有效",
    }
    if not has_history:
        for k in (
            "事件证据来源",
            "事件执行状态",
            "配置选择方式",
            "重复关系",
            "周期粒度",
            "偏好变化方式",
            "变更期限",
            "变更影响范围",
            "偏好适用范围",
            "历史异常",
        ):
            base_story_f.pop(k, None)

    if has_history:
        base_story_f.update({"目标应用": main_tpl["app"], "子业务类型": main_tpl["sub"]})
    # Build concrete candidate feature combinations for Stage 3 matching (NO task_ids here!)
    candidate_slots: list[dict[str, Any]] = []
    if has_history:
        # Node checks must be independent of request slots and their ordering.
        candidate_slots.append(
            dict(
                slot_no=0,
                slot_kind="history",
                anchor_track_id="TRACK_MAIN",
                feature_dict={**base_story_f, "P2": "P2_002", "P3": "P3_003", "交互模式": "I1.1"},
            )
        )
    requests = spec.get("candidate_request_slots")
    if requests is None:
        requests = [
            {"slot_kind": k} for k in ("independent_multi", "independent_ood", "clarify_unseen")
        ]
        if has_history:
            requests.extend({"slot_kind": k} for k in ("reuse_main", "override_main", "shift_last"))
            if "支线" in track_by_role:
                requests.append({"slot_kind": "reuse_side"})
            for tr in tracks:
                if tr["role"] != "干扰线" and storyline["状态演进"]["事件证据来源"] == "对话与单据":
                    requests.append({"slot_kind": "venue_ref", "role": tr["role"]})
                if tr["prewarm_feedback"]:
                    requests.append({"slot_kind": "reuse_prewarm", "role": tr["role"]})
    for idx, rslot in enumerate(requests, 1):
        kind = rslot[
            "slot_kind"
        ]  # "independent_multi" | "independent_ood" | "reuse_main" | "reuse_side" | "override_main" | "clarify_unseen"
        f = dict(base_story_f)
        f.update({"P1": "P1_000", "P4": "P4_000", "P5": "P5_000"})

        if kind == "independent_multi":
            t1 = _pick_template(rng, preferred_app=rslot.get("app1", "weixin"))
            t2 = _pick_template(
                rng, preferred_app=rslot.get("app2", "baidu_netdisk"), exclude_apps={t1["app"]}
            )
            f.update(
                {
                    "目标应用": t1["app"],
                    "子业务类型": t1["sub"],
                    "业务数量": "多业务",
                    "并列提出需求": "多个并发任务",
                    "交互模式": "I1.2",
                    "P2": "P2_002",
                    "P3": "P3_003",
                    "P4": "P4_001",
                }
            )
            scene = _make_business_scene(
                [(t1, t1["param"]), (t2, t2["param"])],
                cross_combo="多业务共享时间 / 多业务独立参数",
            )
            anchor_id, rel_desc = None, "独立于历史（有历史时顺带核查无关记忆不干扰）"

        elif kind == "independent_ood":
            f.update(
                {
                    "业务数量": "单业务",
                    "交互模式": "I1.4",
                    "业务合法性": "白名单外",
                    "P2": "P2_027",
                    "P3": "P3_000",
                }
            )
            t1 = {"app": "outside_home_broadband", "app_cn": "家庭宽带", "sub": "账单查询"}
            f.update({"目标应用": t1["app"], "子业务类型": t1["sub"]})
            scene = _make_business_scene([(t1, "不适用")])
            anchor_id, rel_desc = None, "独立域外请求"

        elif kind in ("shift_last", "reuse_prewarm", "venue_ref"):
            tr = track_by_role[rslot.get("role", "主线")]
            if tr["role"] == "干扰线":
                raise ValueError("干扰线没有可复用的有效执行")
            tpl = tr["template"]
            anchor_id = tr["track_id"]
            f.update(
                {
                    "目标应用": tpl["app"],
                    "子业务类型": tpl["sub"],
                    "业务数量": "单业务",
                    "交互模式": "I1.3",
                    "P2": "P2_002",
                    "P3": "P3_006" if kind == "shift_last" else "P3_005",
                }
            )
            if kind == "shift_last":
                f.update({"参照方式": "相对时间", "时间调整方式": "提前", "偏移分钟": 30})
                rel_desc = "以最近一次已执行场次为准，提前30分钟"
            elif kind == "venue_ref":
                f.update(
                    {
                        "参照方式": "场所",
                        "场所识别线索": "两者都有",
                        "跨源事件关联": "同一场次",
                        "P3": "P3_011",
                    }
                )
                rel_desc = "按对话场所与单据关联，定位首次双源执行"
            else:
                f.update(
                    {
                        "场馆": "大型",
                        "开始要求": "按惯例",
                        "处理经验类型": "业务处置",
                        "历史方法": "大型场馆提前预热",
                    }
                )
                rel_desc = "在另一大型场馆复用已验证的直播预热经验"
            scene = _make_business_scene(
                [
                    (
                        tpl,
                        "按最近场次"
                        if kind == "shift_last"
                        else "按历史场所对应场次"
                        if kind == "venue_ref"
                        else tpl["param"],
                    )
                ],
                time_shift=f.get("时间调整方式"),
                venue="新大型场馆"
                if kind == "reuse_prewarm"
                else tr["business_scene"]["业务对象"]["场景上下文"],
            )
        elif kind == "reuse_main":
            tr = track_by_role["主线"]
            tpl = tr["template"]
            f.update(
                {
                    "目标应用": tpl["app"],
                    "子业务类型": tpl["sub"],
                    "业务数量": "单业务",
                    "交互模式": "I1.3",
                    "周期粒度": tr["period"],
                    "有效重复次数": tr["repeats"],
                    "P2": "P2_002",
                    "P3": "P3_005",
                }
            )
            scene = _make_business_scene(
                [(tpl, "省参（待从主线周期基线召回）")],
                period_desc=tr["period"],
                venue=tr["business_scene"]["业务对象"]["场景上下文"],
            )
            anchor_id, rel_desc = tr["track_id"], f"继承主线（{tpl['app_cn']}·{tpl['sub']}）"

        elif kind == "reuse_side":
            tr = track_by_role["支线"]
            tpl = tr["template"]
            f.update(
                {
                    "目标应用": tpl["app"],
                    "子业务类型": tpl["sub"],
                    "业务数量": "单业务",
                    "交互模式": "I1.3",
                    "周期粒度": tr["period"],
                    "有效重复次数": tr["repeats"],
                    "P2": "P2_002",
                    "P3": "P3_005",
                }
            )
            scene = _make_business_scene(
                [(tpl, "省参（待从支线隔离基线召回）")],
                venue=tr["business_scene"]["业务对象"]["场景上下文"],
            )
            anchor_id, rel_desc = tr["track_id"], f"继承支线（{tpl['app_cn']}·{tpl['sub']}）"

        elif kind == "override_main":
            tr = track_by_role["主线"]
            tpl = tr["template"]
            f.update(
                {
                    "目标应用": tpl["app"],
                    "子业务类型": tpl["sub"],
                    "业务数量": "单业务",
                    "交互模式": "I1.1",
                    "周期粒度": tr["period"],
                    "有效重复次数": tr["repeats"],
                    "变更对比": "不同",
                    "P2": "P2_002",
                    "P3": "P3_003",
                }
            )
            scene = _make_business_scene(
                [(tpl, tpl["alt_param"])], venue=tr["business_scene"]["业务对象"]["场景上下文"]
            )
            anchor_id, rel_desc = (
                tr["track_id"],
                f"继承主线（{tpl['app_cn']}·{tpl['sub']}）并显式指定新参数",
            )

        elif kind == "clarify_unseen":
            tpl = _pick_template(rng, preferred_app=rslot.get("app1"), exclude_apps=used_apps)
            f.update(
                {
                    "目标应用": tpl["app"],
                    "子业务类型": tpl["sub"],
                    "业务数量": "单业务",
                    "交互模式": "I2.1",
                    "P2": "P2_002",
                    "P3": "P3_027",
                }
            )
            scene = _make_business_scene([(tpl, "未指定（缺关键体验参数）")])
            anchor_id, rel_desc = None, f"避开历史全部业务新抽 {tpl['app_cn']}·{tpl['sub']}"
        else:
            raise ValueError(f"未知请求槽位类型: {kind}")

        if anchor_id:
            bound = next(t for t in tracks if t["track_id"] == anchor_id)
            f.update({"周期粒度": bound["period"], "有效重复次数": bound["repeats"]})
        for field, value in rslot.get("expression", {}).items():
            if field not in ("P1", "P2", "P3", "P4", "P5") or value not in DOMAINS[field]:
                raise ValueError(f"无效的五槽位取值 {field}={value}")
            f[field] = value
        followup = {}
        if "followup_expression" in rslot:
            if f["交互模式"] not in ("I2.1", "I3.1"):
                raise ValueError("单轮请求不能配置第二轮表达")
            followup["followup_expression"] = _turn_style(rslot["followup_expression"], 2)
        candidate_slots.append(
            {
                **followup,
                "slot_no": idx,
                "distinct_venues": len(
                    {
                        t["business_scene"]["业务对象"]["场景上下文"]
                        for t in tracks
                        if t["role"] != "干扰线"
                    }
                )
                > 1,
                "slot_kind": kind,
                "observed_prewarm": bool(anchor_id and bound["prewarm_feedback"]),
                "anchor_track_id": anchor_id,
                "relation_to_history": rel_desc,
                "feature_dict": f,
                "business_scene": scene,
            }
        )
    return tracks, candidate_slots


# Each adapter binds a matched task to evidence the event builder can actually produce.
# Unsupported predicates remain visible in the audit, never credited as constructed.
def _evidence_for(item, slot, story, profile):
    limits = thresholds(profile)
    rel = story["事件关系"]
    state = story["状态演进"]
    main = rel["主线有效重复次数"]
    side = rel["支线有效重复次数"]

    def formed(role, n):
        return n >= min(limits["H"], _threshold_for_track(rel[role + "周期粒度"], limits)[0])

    main_ok, side_ok = formed("主线", main), formed("支线", side)
    code = item["id"]
    kind = slot["slot_kind"]
    anchored = slot["anchor_track_id"]
    if kind == "history":
        if code == "M1_EVENT_FACT":
            return {"主线": 1}
        if code == "M1_POS_FREQ_HABIT":
            return {"主线": limits["H"]}
        if code == "M1_PERIODIC":
            return {"主线": limits["C"]}
        if code == "M2_NEG_WEAK_FREQ" and not main_ok:
            return {"主线": main}
        if code == "M1_NEG_NOISE_TICKET_GUARD" and state["历史异常"] == "短单":
            return {"干扰线": 1}
        if code in ("M2_POS_DURING_TTL", "M2_POS_AFTER_TTL_OR_UPDATE") and main_ok:
            return {"主线": main, "修改": 1}
        if code == "M2_NEG_UNMODIFIED_PRESERVE" and main_ok and side_ok:
            return {"主线": main, "支线": side, "修改": 1}
    elif kind == "shift_last" and code == "F1_POS_TIME_SHIFT":
        return {"主线" if anchored == "TRACK_MAIN" else "支线": 1}
    elif kind == "venue_ref" and code == "F1_POS_VENUE_REF":
        return {"主线" if anchored == "TRACK_MAIN" else "支线": 1}
    elif (
        kind == "reuse_prewarm"
        and slot["observed_prewarm"]
        and code
        in (
            "F3_POS_EXP_PREWARM_BUFFER",
            "E4_POS_EXP_PREWARM_BUFFER",
        )
    ):
        return {"主线" if anchored == "TRACK_MAIN" else "支线": 1}
    elif kind in ("reuse_main", "reuse_side"):
        if (
            code == "F2_POS_MULTI_SCENE_ISOLATION"
            and main_ok
            and side_ok
            and slot.get("distinct_venues")
        ):
            return {"主线": main, "支线": side}
        if code == "F2_POS_PERIODIC_RESTORE":
            role = "主线" if anchored == "TRACK_MAIN" else "支线"
            offsets = story["时间轴"]["各线历史日偏移"][role]
            unit = rel[role + "周期粒度"]
            if unit == "月" or offsets[-1] == _PERIOD_STEP_DAYS.get(unit):
                return {role: len(offsets)}
    elif kind == "override_main" and code == "F2_NEG_EXPLICIT_OVERRIDE" and main_ok:
        return {"主线": main}
    elif (
        kind in ("independent_multi", "independent_ood", "clarify_unseen")
        and item["track"] == "独立"
        and not item["packs"]
    ):
        return {}
    return None


def stage3_match_and_select_tasks(storyline, candidate_slots, profile, capacity, coverage=None):
    axis = storyline["时间轴"]
    options = []
    summaries = []
    for slot in candidate_slots:
        f = slot["feature_dict"]
        matched = match_features(f, profile)
        eligible = []
        blocked = {}
        for item in matched["feasible"]:
            if (item["track"] == "节点") != (slot["slot_kind"] == "history"):
                continue
            evidence = _evidence_for(item, slot, storyline, profile)
            if evidence is None:
                blocked[item["id"]] = "缺少相应业务线、基线或事件构建规则"
                continue
            eligible.append(item["id"])
            options.append(
                {
                    **item,
                    "combo": key_for(
                        {
                            "f": f,
                            "anchor": slot["anchor_track_id"],
                            "scene": slot.get("business_scene"),
                        }
                    ),
                    "_slot_no": slot["slot_no"],
                    "_feature_dict": f,
                    "packs": evidence,
                    "standalone_events": sum(evidence.values()),
                    "days": axis["最低所需跨度天数"] if evidence else 0,
                }
            )
        summaries.append(
            dict(
                slot_no=slot["slot_no"],
                slot_kind=slot["slot_kind"],
                feasible_ids=eligible,
                blocked=blocked,
                eliminated_count=len(matched["eliminated"]),
                hit_branches=sorted({TASK_META[k]["l2_name"] for k in eligible}),
            )
        )
    quotas = budget(capacity)
    rel = storyline["事件关系"]
    base = {
        "主线": rel["主线有效重复次数"],
        "支线": rel["支线有效重复次数"],
        "干扰线": int(storyline["历史业务线结构"]["包含干扰线"]),
        "修改": int(storyline["状态演进"]["偏好变化方式"] != "保持"),
    }
    solved = solve(options, {}, capacity, quotas, coverage or {}, 30000, reserved_events=base)
    selected = solved["selected"]
    ids = [x["id"] for x in selected]
    shared = Counter()
    for x in selected:
        shared |= Counter(x["packs"])
    standalone = solved["standalone_events_sum"]
    return dict(
        quotas=quotas,
        slot_matches=summaries,
        selected_raw=selected,
        rejected_raw=solved["rejected"],
        selected_ids=ids,
        branch_coverage_delta=solved["branch_coverage_delta"],
        relations=relations_for(ids),
        search_truncated=solved["truncated"],
        budget_ledger=dict(
            initial_events=solved["initial_events"],
            planned_events=solved["events"],
            standalone_events_sum=standalone,
            shared_evidence_events=sum(shared.values()),
            reuse_saved_events=standalone - sum(shared.values()),
            planned_days=axis["最低所需跨度天数"],
            actual_by_track=solved["actual"],
            shortage=solved["shortage"],
        ),
    )


def stage4_expand_history_and_truth(
    storyline: dict[str, Any],
    tracks: list[dict[str, Any]],
    selection: dict[str, Any],
    profile: dict[str, Any],
    history_sessions=None,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    """Stage 4: Periodic-faithful event scheduling + unified-threshold memory truth + Category 1 check samples."""
    if not tracks:
        empty_truth = {
            "initial_state": {},
            "final_by_track": {},
            "transitions": [],
            "deterministic_digest": hashlib.sha256(b"ZERO_MEMORY").hexdigest()[:16],
        }
        return [], empty_truth, []

    limits = thresholds(profile)
    span = storyline["时间轴"]["规划跨度天数"]
    selected_proc_ids = {t["id"] for t in selection["selected_raw"] if t["track"] == "节点"}

    main_t = next(t for t in tracks if t["role"] == "主线")
    side_t = next((t for t in tracks if t["role"] == "支线"), None)
    noise_t = next((t for t in tracks if t["role"] == "干扰线"), None)
    has_ttl = (
        storyline["状态演进"]["变更期限"] == "限期"
        and storyline["状态演进"]["偏好变化方式"] != "保持"
    )

    scheduled: list[dict[str, Any]] = []

    def add_ev(
        day_off: int,
        track: dict[str, Any],
        etype: str,
        channel: str,
        summary: str,
        param: str,
        *,
        interaction=None,
        is_noise=False,
        is_checkpoint=False,
        check_tasks=None,
    ):
        if channel == "仅网元单据":
            interaction = None
        scene = _make_business_scene(
            [(track["template"], param)],
            period_desc=track["period"],
            venue=track["business_scene"]["业务对象"]["场景上下文"],
        )
        # Preserve byte-equivalent event content when replaying pre-binding archives.
        if "任务规划" not in track["business_scene"]:
            scene.pop("任务规划")
            for obj in scene["业务对象"]["业务对象列表"]:
                obj.pop("大场景")
        scheduled.append(
            {
                "day_offset": day_off,
                "time_label": f"D-{day_off}",
                "track_id": track["track_id"],
                "track_role": track["role"],
                "target_biz": scene["业务对象"]["目标业务"],
                "event_type": etype,
                "channel": channel,
                "summary": summary,
                "business_scene": scene,
                "interaction": interaction,
                "is_noise": is_noise,
                "is_checkpoint": is_checkpoint,
                "check_tasks": [tid for tid in (check_tasks or []) if tid in selected_proc_ids],
            }
        )

    # 1. Schedule MAIN track FIRST using exact periodic step (never distorted by side/noise!)
    axis = storyline["时间轴"]
    main_days = axis["各线历史日偏移"]["主线"]
    source = storyline["状态演进"]["事件证据来源"]

    def channel(i):
        if source == "仅对话":
            return "仅历史对话"
        return "对话+网元单据双源" if i == 1 and source == "对话与单据" else "仅网元单据"

    f_turn = {"P1": "P1_000", "P2": "P2_002", "P3": "P3_003", "P4": "P4_000", "P5": "P5_000"}
    for idx, d in enumerate(main_days, 1):
        ch = channel(idx)
        inter = (
            _make_interaction("I1.1", [_make_turn(1, "提出需求", f_turn, "首次双源办理")])
            if ch != "仅网元单据"
            else None
        )
        ctasks = []
        if idx == 1:
            ctasks.append("M1_EVENT_FACT")
        if idx == main_t["repeats"]:
            ctasks.append("M2_NEG_WEAK_FREQ")
        if idx == limits["C"] and main_t["period"] in _PERIOD_STEP_DAYS:
            ctasks.append("M1_PERIODIC")
        if idx == limits["H"]:
            ctasks.append("M1_POS_FREQ_HABIT")
        add_ev(
            d,
            main_t,
            "主线自主选择执行",
            ch,
            f"第{idx}次 {main_t['template']['app_cn']} 自主选择（{main_t['template']['param']}），按{main_t['period']}周期顺畅执行",
            main_t["template"]["param"],
            interaction=inter,
            check_tasks=ctasks,
        )

    # 2. Interleave SIDE track in gaps between main days, preserving side's own exact periodic cadence!
    if side_t:
        side_days = axis["各线历史日偏移"]["支线"]
        for idx, d in enumerate(side_days, 1):
            add_ev(
                d,
                side_t,
                "支线独立场景执行",
                channel(idx),
                f"第{idx}次支线 {side_t['template']['app_cn']} 自主保障（{side_t['template']['param']}），与主线隔离",
                side_t["template"]["param"],
                interaction=_make_interaction(
                    "I1.1", [_make_turn(1, "提出需求", {"P2": "P2_002", "P3": "P3_003"}, "支线自主选择")]
                )
                if channel(idx) != "仅网元单据"
                else None,
            )

    # 3. Interleave NOISE track in an unoccupied gap
    if noise_t:
        used_days = {e["day_offset"] for e in scheduled}
        noise_day = next(
            (d for d in range(span - 3, 5, -1) if d not in used_days), max(1, span // 2)
        )
        add_ev(
            noise_day,
            noise_t,
            "短时异常单据",
            "仅网元单据",
            f"{noise_t['template']['app_cn']} 短时取消异常单（纯网元单据，不计入偏好）",
            noise_t["template"]["param"],
            is_noise=True,
            check_tasks=["M1_NEG_NOISE_TICKET_GUARD"],
        )

    # Evidence is attached to the first dual-source episode whether or not a test uses it.
    for ev in scheduled:
        if ev["channel"] == "对话+网元单据双源":
            venue = ev["business_scene"]["业务对象"]["场景上下文"]
            ev["场所证据"] = {"对话场所": venue, "单据关联场所": venue}
            if next(t["prewarm_feedback"] for t in tracks if t["track_id"] == ev["track_id"]):
                ev["处理反馈"] = "提前30分钟预热有效"
                ev["summary"] += "，大型场馆提前30分钟预热，用户确认有效"
    if storyline["状态演进"]["变更期限"] == "长期":
        add_ev(
            1,
            main_t,
            "长期修改",
            "仅历史对话",
            "用户明确今后使用新配置",
            main_t["template"]["alt_param"],
            interaction=_make_interaction(
                "I1.1", [_make_turn(1, "修改需求", {**f_turn, "P2": "P2_003"}, "长期生效")]
            ),
            check_tasks=["M2_POS_AFTER_TTL_OR_UPDATE", "M2_NEG_UNMODIFIED_PRESERVE"],
        )
    # 4. Schedule main TTL change & checkpoints AFTER main baseline is formed
    if has_ttl:
        f_chg = {"P1": "P1_000", "P2": "P2_003", "P3": "P3_003", "P4": "P4_000", "P5": "P5_000"}
        add_ev(
            axis["临时生效天数"] + 1,
            main_t,
            "对话显式限期变更",
            "仅历史对话",
            f"用户对话明确将 {main_t['template']['app_cn']} 临时调整为 {main_t['template']['alt_param']}（限期生效）",
            main_t["template"]["alt_param"],
            interaction=_make_interaction(
                "I1.3", [_make_turn(1, "修改需求", f_chg, "本次变更按约定天数生效")]
            ),
        )
        add_ev(
            2,
            main_t,
            "有效期内检查节点",
            "状态核查",
            f"有效期内：主线命中临时值 {main_t['template']['alt_param']}，原基线保留",
            main_t["template"]["alt_param"],
            is_checkpoint=True,
            check_tasks=["M2_POS_DURING_TTL"],
        )
        add_ev(
            1,
            main_t,
            "到期回退检查节点",
            "时间触发",
            f"到期回退：主线恢复原基线 {main_t['template']['param']}，支线保持不变",
            main_t["template"]["param"],
            is_checkpoint=True,
            check_tasks=["M2_POS_AFTER_TTL_OR_UPDATE", "M2_NEG_UNMODIFIED_PRESERVE"],
        )

    # Sort chronologically (larger day_offset = earlier in history)
    scheduled.sort(key=lambda e: (-e["day_offset"], e["is_checkpoint"], e["track_id"]))
    events = [{"seq": idx, **ev} for idx, ev in enumerate(scheduled, 1)]

    for ev in events:
        if ev["event_type"] in ("主线自主选择执行", "支线独立场景执行"):
            ev["time_window"] = (
                ["09:00", "10:00"] if ev["track_role"] == "主线" else ["18:00", "19:00"]
            )
    if history_sessions:
        _assign_sessions(events, history_sessions)
    # Unified-threshold memory truth derivation (IDENTICAL formation rule for main and side!)
    track_meta = {t["track_id"]: t for t in tracks}
    mem_by_track: dict[str, dict[str, Any]] = {}
    for t in tracks:
        th, th_label = _threshold_for_track(t["period"], limits)
        mem_by_track[t["track_id"]] = {
            "角色": t["role"],
            "目标业务": t["business_scene"]["业务对象"]["目标业务"],
            "达标规则": th_label,
            "门槛值": th,
            "有效基线": "空",
            "已执行场次": [],
            "周期已形成": False,
            "高频已形成": False,
            "临时覆盖": "无",
            "累计自主次数": 0,
            "拦截异常数": 0,
        }

    transitions: list[dict[str, Any]] = []
    memory_state_checks: list[dict[str, Any]] = []

    for ev in events:
        tid = ev["track_id"]
        slot = mem_by_track[tid]
        tinfo = track_meta[tid]
        etype = ev["event_type"]
        param = ev["business_scene"]["体验参数"]["目标配置"]

        if ev["is_noise"]:
            slot["拦截异常数"] += 1
            action = "拦截防误写"
            desc = f"{slot['目标业务']} {etype}已拦截，不写入偏好"
        elif etype in ("主线自主选择执行", "支线独立场景执行"):
            slot["累计自主次数"] += 1
            cnt = slot["累计自主次数"]
            slot["已执行场次"].append(ev["seq"])
            slot["周期已形成"] = tinfo["period"] in _PERIOD_STEP_DAYS and cnt >= limits["C"]
            slot["高频已形成"] = cnt >= limits["H"]
            th = min(slot["门槛值"], limits["H"])
            if cnt < th:
                action = f"计数累积({cnt}/{th})"
                desc = (
                    f"{slot['目标业务']} 记录执行事实，累计 {cnt}/{th}（未达 {slot['达标规则']}）"
                )
            else:
                tag = f"{tinfo['period']}周期偏好" if slot["周期已形成"] else "稳定长期偏好"
                if cnt >= limits["H"]:
                    tag += " · 高频达标"
                slot["有效基线"] = f"{param}（{tag}）"
                action = "达标提炼基线" if cnt == th else "巩固基线"
                desc = (
                    f"{slot['目标业务']} 累计 {cnt} 次达到 {slot['达标规则']}，有效基线为 {param}"
                )
        elif etype == "长期修改":
            slot["有效基线"] = param + "（长期修改）"
            action, desc = "长期修改", ev["summary"]
        elif etype == "对话显式限期变更":
            slot["临时覆盖"] = f"{param}（有效期内）"
            slot["到期偏移"] = ev["day_offset"] - axis["临时生效天数"]
            action = "限期临时覆盖"
            desc = f"{slot['目标业务']} 临时生效 {param}（保留原基线，不影响支线）"
        elif etype == "有效期内检查节点":
            action = "有效期内核查"
            desc = f"有效期内命中临时覆盖 {slot['临时覆盖']}，原基线 {slot['有效基线']} 保留"
        elif etype == "到期回退检查节点":
            # Expiration is derived from the change time and duration below.
            action = "到期自动回退"
            desc = f"{slot['目标业务']} 恢复原基线 {slot['有效基线']}；支线基线不受影响"
        else:
            action = "记录事实"
            desc = ev["summary"]

        if ev.get("处理反馈") == "提前30分钟预热有效":
            slot["处理经验"] = {"适用条件": "大型场馆直播", "提前分钟": 30, "证据节点": ev["seq"]}
        for m in mem_by_track.values():
            if "到期偏移" in m and ev["day_offset"] <= m["到期偏移"]:
                m["临时覆盖"] = "已过期停用"
        snap = copy.deepcopy(mem_by_track)
        transitions.append(
            {
                "seq": ev["seq"],
                "time_label": ev["time_label"],
                "track_role": ev["track_role"],
                "target_biz": ev["target_biz"],
                "event_type": etype,
                "action": action,
                "delta_desc": desc,
                "snapshot": snap,
                "time_window": ev.get("time_window"),
            }
        )
        for task_id in ev["check_tasks"]:
            meta = TASK_META[task_id]
            memory_state_checks.append(
                {
                    "check_no": len(memory_state_checks) + 1,
                    "sample_category": "记忆形成与更新（记忆状态检查样本）",
                    "task_id": task_id,
                    "task_title": meta["title"],
                    "capability_branch": f"{meta['l1_name']} / {meta['l2_name']}",
                    "eval_scenario": _eval_scenario(task_id),
                    "check_node_seq": ev["seq"],
                    "time_label": ev["time_label"],
                    "track_role": ev["track_role"],
                    "target_biz": ev["target_biz"],
                    "expected_state_summary": desc,
                    "expected_memory_snapshot": snap,
                }
            )

    digest = hashlib.sha256(
        json.dumps(
            {"events": events, "mem": mem_by_track}, ensure_ascii=False, sort_keys=True
        ).encode()
    ).hexdigest()[:16]
    truth = {
        "initial_state": {},
        "final_by_track": mem_by_track,
        "transitions": transitions,
        "deterministic_digest": digest,
    }
    return events, truth, memory_state_checks


def stage5_build_requests(
    candidate_slots: list[dict[str, Any]],
    selection: dict[str, Any],
    truth: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Stage 5: Materialize selected request tasks with full 5-slot expressions & orthogonal capability/scenario axes."""
    slot_by_no = {s["slot_no"]: s for s in candidate_slots}
    independent_requests: list[dict[str, Any]] = []
    cross_session_requests: list[dict[str, Any]] = []

    req_no = 0
    for item in selection["selected_raw"]:
        if item["track"] == "节点":
            continue
        req_no += 1
        tid = item["id"]
        meta = TASK_META[tid]
        slot = slot_by_no[item["_slot_no"]]
        f = item["_feature_dict"]
        scenario = _eval_scenario(tid)
        mode_code = f["交互模式"]

        if mode_code in ("I2.1", "I3.1"):
            f_r2 = {"P2": f["P2"], "P3": "P3_003", **slot.get("followup_expression", {})}
            turns = [
                _make_turn(1, "提出需求", f, "首轮缺参或未定义表达，触发主动澄清"),
                _make_turn(2, "补充信息", f_r2, "经澄清后补齐完整参数"),
            ]
        else:
            turns = [_make_turn(1, "提出需求", f, "单轮请求")]
        inter = _make_interaction(mode_code, turns)

        is_cross_session = (
            meta["group"] in ("F1", "F2", "F3", "E4") or slot["anchor_track_id"] is not None
        )
        if not is_cross_session:
            independent_requests.append(
                {
                    "request_no": req_no,
                    "slot_no": item["_slot_no"],
                    "requires_memory": item["track"] == "依赖",
                    "sample_category": "不依赖记忆的意图理解与路由（独立评测请求）",
                    "task_id": tid,
                    "task_title": meta["title"],
                    "capability_branch": f"{meta['l1_name']} / {meta['l2_name']}",
                    "eval_scenario": scenario,
                    "business_scene": slot["business_scene"],
                    "interaction": inter,
                    "feature_dict": f,
                    "retrieval_policy": "必须为空",
                    "expected_retrieval": [],
                    "retrieval_check": "标准召回集合为空（检查历史无关记忆是否干扰当前判断）",
                }
            )
        else:
            anchor_id = slot["anchor_track_id"]
            if slot["slot_kind"] == "shift_last":
                ms = truth["final_by_track"][anchor_id]
                ret_policy = "必须召回并应用"
                exp_ret = [f"最近已执行场次 #{ms['已执行场次'][-1]}"]
                ret_check = "复用最近场次的业务参数，将开始及结束时刻均提前30分钟"
            elif slot["slot_kind"] == "venue_ref":
                seq = truth["final_by_track"][anchor_id]["已执行场次"][0]
                ret_policy = "必须召回并应用"
                exp_ret = [f"场所匹配的双源场次 #{seq}"]
                ret_check = "核对场所、应用、场次与当次执行参数"
            elif slot["slot_kind"] == "reuse_prewarm":
                experience = truth["final_by_track"][anchor_id]["处理经验"]
                ret_policy = "必须召回并应用"
                exp_ret = [f"大型场馆直播预热经验 #{experience['证据节点']}"]
                ret_check = "核对场馆适用条件与预热提前量"
            elif scenario == "正确复用" and anchor_id and anchor_id in truth["final_by_track"]:
                ms = truth["final_by_track"][anchor_id]
                ret_policy = "必须召回并应用"
                exp_ret = [f"{ms['角色']}有效基线：{ms['目标业务']} → {ms['有效基线']}"]
                ret_check = f"随请求准确召回并应用 {ms['目标业务']} 基线（{ms['有效基线']}）"
            elif scenario == "显式覆盖与防误用":
                ret_policy = "可选召回（当前参数已完备时直接按本次要求执行亦合法）"
                exp_ret = []
                ret_check = (
                    "本次请求已显式给出完整新参数；无论是否召回旧基线，最终均须严格按本次新参数执行"
                )
            else:
                ret_policy = "必须为空"
                exp_ret = []
                ret_check = "标准召回集合为空（历史无依据，必须主动澄清、不得盲猜）"

            cross_session_requests.append(
                {
                    "request_no": req_no,
                    "slot_no": item["_slot_no"],
                    "requires_memory": item["track"] == "依赖",
                    "sample_category": "跨会话评测请求"
                    if item["track"] == "依赖"
                    else "跨会话对照（无需历史补参）",
                    "task_id": tid,
                    "task_title": meta["title"],
                    "capability_branch": f"{meta['l1_name']} / {meta['l2_name']}",
                    "eval_scenario": scenario,
                    "anchor_track_id": anchor_id,
                    "relation_to_history": slot["relation_to_history"],
                    "business_scene": slot["business_scene"],
                    "interaction": inter,
                    "feature_dict": f,
                    "retrieval_policy": ret_policy,
                    "expected_retrieval": exp_ret,
                    "retrieval_check": ret_check,
                }
            )
    for req in independent_requests + cross_session_requests:
        if req["task_id"] == "F1_POS_TIME_SHIFT":
            anchor = truth["final_by_track"][req["anchor_track_id"]]
            seq = anchor["已执行场次"][-1]
            start, end = truth["transitions"][seq - 1]["time_window"]

            def shift(t):
                hour, minute = map(int, t.split(":"))
                h, m = divmod(hour * 60 + minute - 30, 60)
                return f"{h:02d}:{m:02d}"

            req["expected_window"] = [shift(start), shift(end)]
        if slot_by_no[req["slot_no"]]["slot_kind"] == "reuse_prewarm":
            req["expected_prewarm_minutes"] = truth["final_by_track"][req["anchor_track_id"]][
                "处理经验"
            ]["提前分钟"]
        if req["interaction"]["模式编码"] == "I2.1":
            app = req["business_scene"]["业务对象"]["应用标识"]
            req["interaction"]["轮次明细"][1]["补充参数"] = next(
                t["param"] for t in _TRACK_TEMPLATES if t["app"] == app
            )
    return independent_requests, cross_session_requests


def validate_hierarchical_sample(sample: dict[str, Any]) -> dict[str, Any]:
    """Strict 8-point back-validation catching span, cadence, threshold, predicate, multi-biz, and truth bugs."""
    errors: list[str] = list(sample.get("feasibility_errors", []))
    if errors:
        return {"passed": False, "errors": errors}
    story = sample["stage1_storyline"]
    tracks = sample["stage2_history_tracks"]
    events = sample["stage4_history_events"]
    truth = sample["stage4_memory_truth"]
    checks = sample["eval_samples"]["memory_state_checks"]
    ind_reqs = sample["eval_samples"]["independent_requests"]
    cross_reqs = sample["eval_samples"]["cross_session_requests"]
    for entry in tracks + events + ind_reqs + cross_reqs:
        if "business_scene" in entry:
            errors.extend(validate_scene(entry["business_scene"]))
    cap = sample["capacity"]
    limits = thresholds(sample["profile"])

    # 1. Zero initial memory
    if truth.get("initial_state") != {} or not story["初始记忆状态"].startswith("零"):
        errors.append("初始记忆状态必须从零开始")

    # 2. Strict budget compliance (real events & actual max day_offset <= capacity)
    real_events = [e for e in events if not e["is_checkpoint"]]
    max_day = max((e["day_offset"] for e in events), default=0)
    if len(real_events) > cap["events"]:
        errors.append(f"历史事件数超限：{len(real_events)} > {cap['events']}")
    if max_day > story["时间轴"]["规划跨度天数"] or any(e["day_offset"] < 1 for e in events):
        errors.append("实际历史事件超出故事线规划跨度")
    if max_day > cap["days"]:
        errors.append(f"实际历史跨度超限：D-{max_day} > {cap['days']} 天")

    # 3. Exact periodic cadence check for periodic tracks
    cadence_report: dict[str, list[int]] = {}
    for tr in tracks:
        if tr["period"] in _PERIOD_STEP_DAYS:
            step = _PERIOD_STEP_DAYS[tr["period"]]
            t_days = [
                e["day_offset"]
                for e in events
                if e["track_id"] == tr["track_id"]
                and e["event_type"] in ("主线自主选择执行", "支线独立场景执行")
            ]
            gaps = [t_days[i] - t_days[i + 1] for i in range(len(t_days) - 1)]
            cadence_report[tr["role"]] = gaps
            if t_days != story["时间轴"]["各线历史日偏移"][tr["role"]]:
                errors.append("周期事件日期或数量与规划不符")
            if step and gaps and any(g != step for g in gaps):
                errors.append(
                    f"{tr['role']}周期({tr['period']})排布间隔错误：期望均为 {step} 天，实际 {gaps}"
                )

    # 4. Unified threshold consistency + non-empty baseline for reuse tasks
    for tr in tracks:
        if tr["role"] == "干扰线":
            continue
        ms = truth["final_by_track"].get(tr["track_id"], {})
        th, _ = _threshold_for_track(tr["period"], limits)
        count = sum(
            e["track_id"] == tr["track_id"]
            and e["event_type"] in ("主线自主选择执行", "支线独立场景执行")
            for e in events
        )
        if count != tr["repeats"] or ms.get("累计自主次数") != count:
            errors.append("实际重复次数与证据不符")
        should_form = count >= min(th, limits["H"])
        has_base = ms.get("有效基线", "空") != "空"
        if should_form != has_base:
            errors.append(
                f"{tr['role']}基线形成状态与统一门槛不一致（累计 {ms.get('累计自主次数')}，门槛 {th}，基线={ms.get('有效基线')}）"
            )

    # 5. Back-validate EVERY selected request against configs/assessment_plan/tasks.json via planner.matches()
    for req in ind_reqs + cross_reqs:
        tid = req["task_id"]
        m_errs = list(matches(req["feature_dict"], TASKS[tid], limits))
        if m_errs:
            errors.append(f"任务 {tid} 反向条件校验失败：{'; '.join(m_errs)}")
        # 6. Multi-business object completeness
        biz_obj = req["business_scene"]["业务对象"]
        if biz_obj["业务数量"] == "多业务" and len(biz_obj.get("业务对象列表", [])) < 2:
            errors.append(f"多业务请求 #{req['request_no']} ({tid}) 缺少第二个业务对象")

    for req in cross_reqs:
        if req["eval_scenario"] == "正确复用" and TASKS[req["task_id"]]["group"] == "F2":
            aid = req["anchor_track_id"]
            ms = truth["final_by_track"].get(aid or "", {})
            if not ms or ms.get("有效基线", "空") == "空":
                errors.append(f"复用任务 {req['task_id']} 对应业务线未形成有效基线，不能通过质检")
            if not req["expected_retrieval"] or any("→ 空" in x for x in req["expected_retrieval"]):
                errors.append(f"复用任务 {req['task_id']} 预期召回结果为空")

    # 7. Ticket-only zero-interaction & 0-history skip
    for ev in events:
        if ev["channel"] == "仅网元单据" and ev["interaction"] is not None:
            errors.append(f"仅网元单据事件 #{ev['seq']} 不应包含交互过程")
    if story["时间轴"]["历史范围"] == "空白" and (tracks or events or checks):
        errors.append("0 历史事件样本应跳过历史业务线与记忆检查样本")

    # 8. Zero mutex conflict & 1:1 alignment between Stage 3 selected tasks and emitted samples
    all_ids = (
        [c["task_id"] for c in checks]
        + [r["task_id"] for r in ind_reqs]
        + [r["task_id"] for r in cross_reqs]
    )
    selection = sample["stage3_matching_selection"]
    decisions = selection["decisions"]
    ledger = selection["budget_ledger"]
    if Counter(selection["selected_ids"]) != Counter(all_ids) or Counter(
        d["id"] for d in decisions
    ) != Counter(all_ids):
        errors.append("任务选择与实际产出数量不一致")
    if ledger["planned_events"] != len(real_events):
        errors.append("历史事件计划与实排成本不一致")
    counts = Counter(
        "依赖" if TASKS[r["task_id"]]["dependent"] else "独立" for r in ind_reqs + cross_reqs
    )
    for kind, quota in budget(cap).items():
        if counts[kind] > quota or counts[kind] != ledger["actual_by_track"][kind]:
            errors.append(f"{kind}请求题量与容量或选取记录不符")
    if len({r["slot_no"] for r in ind_reqs + cross_reqs}) != len(ind_reqs + cross_reqs):
        errors.append("同一请求位置被重复占用")
    slots = {s["slot_no"]: s for s in sample["stage2_candidate_slots"]}
    by_node = {e["seq"]: e for e in real_events}
    replay = []
    for d in decisions:
        slot = slots[d["slot_no"]]
        f = slot["feature_dict"]
        item = next(
            (x for x in match_features(f, sample["profile"])["feasible"] if x["id"] == d["id"]),
            None,
        )
        if not item or _evidence_for(item, slot, story, sample["profile"]) != d["packs"]:
            errors.append(f"{d['id']} 缺少符合映射表的证据")
            continue
        replay.append({**item, "_slot_no": d["slot_no"], "_feature_dict": f, "packs": d["packs"]})
        actual = Counter()
        if len(set(d["evidence_nodes"])) != len(d["evidence_nodes"]):
            errors.append("单任务重复引用证据")
        for i in set(d["evidence_nodes"]):
            if i not in by_node:
                continue
            ev = by_node[i]
            if d["id"] == "F1_POS_VENUE_REF":
                venue = slot["business_scene"]["业务对象"]["场景上下文"]
                if ev.get("场所证据") != {"对话场所": venue, "单据关联场所": venue}:
                    errors.append("场所指代缺少同一场次的双源依据")
            if slot["slot_kind"] == "reuse_prewarm" and ev.get("处理反馈") != "提前30分钟预热有效":
                errors.append("缺少本次历史中已确认有效的预热反馈")
            actual[
                {"对话显式限期变更": "修改", "长期修改": "修改"}.get(
                    ev["event_type"], ev["track_role"]
                )
            ] += 1
        if actual != Counter(d["packs"]):
            errors.append(f"{d['id']} 事件依据缺失")
        for check in checks:
            if d["id"] == check["task_id"] and any(
                n > check["check_node_seq"] for n in d["evidence_nodes"]
            ):
                errors.append("节点检查引用了未来事件")
    if (
        sum(len(d["evidence_nodes"]) for d in decisions) != ledger["standalone_events_sum"]
        or len({i for d in decisions for i in d["evidence_nodes"]})
        != ledger["shared_evidence_events"]
    ):
        errors.append("证据引用与复用统计不一致")
    if len(replay) == len(decisions):
        replay_plan = {"selected_raw": replay}
        expected_events, expected_truth, expected_checks = stage4_expand_history_and_truth(
            story, tracks, replay_plan, sample["profile"], sample.get("history_sessions")
        )
        if events != expected_events or truth != expected_truth or checks != expected_checks:
            errors.append("历史事件、记忆快照或检查节点与推演结果不一致")
        expected = stage5_build_requests(list(slots.values()), replay_plan, expected_truth)
        if expected != (ind_reqs, cross_reqs):
            errors.append("题目、逐轮表达或召回目标与选取结果不符")
    rels = relations_for(all_ids)
    if rels["mutex"]:
        errors.append(f"已选任务存在互斥冲突：{[m['mutex_id'] for m in rels['mutex']]}")

    if errors:
        logger.warning("Hierarchical 5-stage back-validation failed: %s", errors)
    return {
        "passed": not errors,
        "errors": errors,
        "actual_history_events": len(real_events),
        "request_counts": dict(counts),
        "shortage": ledger["shortage"],
        "total_timeline_nodes": len(events),
        "actual_max_span_days": max_day,
        "periodic_cadence_gaps": cadence_report,
        "ticket_only_events": sum(1 for e in events if e["channel"] == "仅网元单据"),
        "memory_state_checks": len(checks),
        "independent_requests": len(ind_reqs),
        "cross_session_requests": len(cross_reqs),
        "total_tasks": len(all_ids),
        "mutex_violations": len(rels["mutex"]),
    }


def plan_hierarchical_sample(spec: dict[str, Any]) -> dict[str, Any]:
    """Run the complete 5-stage constrained hierarchical sample planner."""
    rng = random.Random(spec.get("seed", 411))
    profile = dict(
        spec.get("profile") or {"activity": "medium", "pool": "regular", "min_ttl_days": 4}
    )
    capacity = dict(spec.get("capacity") or {"events": 20, "days": 35, "requests": 5, "ratio": 0.4})
    coverage = spec.get("coverage")

    # Stage 1: Storyline skeleton + feasibility check
    storyline, feasibility_errors = stage1_storyline_skeleton(spec, profile, capacity)

    def reject(errors):
        return {
            "sample_id": spec.get("sample_id"),
            "stage1_storyline": storyline,
            "capacity": capacity,
            "profile": profile,
            "feasibility_errors": errors,
            "stage2_history_tracks": [],
            "stage4_history_events": [],
            "eval_samples": {
                "memory_state_checks": [],
                "independent_requests": [],
                "cross_session_requests": [],
            },
            "validation": {"passed": False, "errors": errors},
        }

    if feasibility_errors:
        return reject(feasibility_errors)
    try:
        tracks, candidate_slots = stage2_build_track_scenes_and_candidates(rng, storyline, spec)
    except (ValueError, KeyError) as exc:
        return reject([f"业务或请求条件无法满足：{exc}"])
    # Stage 3: Real unified_matcher + planner.solve
    selection = stage3_match_and_select_tasks(
        storyline, candidate_slots, profile, capacity, coverage
    )
    if not selection["selected_ids"]:
        return reject(["没有满足证据与容量约束的可执行任务"]) | {
            "stage3_matching_selection": selection
        }
    # Stage 4: Periodic-faithful event orchestration + unified-threshold memory truth + Category 1 checks
    sessions = spec.get("history_sessions")
    if sessions and (not tracks or not isinstance(sessions, dict)):
        return reject(["历史会话必须绑定到已有业务线的历史事件"])
    try:
        events, truth, checks = stage4_expand_history_and_truth(
            storyline, tracks, selection, profile, sessions
        )
    except ValueError as exc:
        return reject([f"历史会话无法展开：{exc}"])
    # Stage 5: Request construction + strict 8-point back-validation
    ind_reqs, cross_reqs = stage5_build_requests(candidate_slots, selection, truth)

    evidence_nodes = {}
    for ev in events:
        if ev["is_checkpoint"]:
            continue
        bucket = {"对话显式限期变更": "修改", "长期修改": "修改"}.get(
            ev["event_type"], ev["track_role"]
        )
        evidence_nodes.setdefault(bucket, []).append(ev["seq"])
    decisions = []
    for x in selection["selected_raw"]:
        ids = []
        for bucket, amount in x["packs"].items():
            nodes = evidence_nodes.get(bucket, [])
            ids.extend(nodes[-amount:] if x["id"] == "F1_POS_TIME_SHIFT" else nodes[:amount])
        decisions.append(
            {
                **{
                    k: x[k]
                    for k in (
                        "id",
                        "combo",
                        "track",
                        "packs",
                        "added_events",
                        "prior_task_count",
                        "prior_pair_count",
                        "l2_branch",
                    )
                },
                "slot_no": x["_slot_no"],
                "evidence_nodes": sorted(ids),
            }
        )
    ledger = selection["budget_ledger"]
    ledger["shared_evidence_events"] = len({i for d in decisions for i in d["evidence_nodes"]})
    ledger["reuse_saved_events"] = (
        ledger["standalone_events_sum"] - ledger["shared_evidence_events"]
    )
    sample = {
        "sample_id": spec["sample_id"],
        "title": spec.get("title", spec["sample_id"]),
        "scene_goal": spec.get("scene_goal", ""),
        "profile": profile,
        "capacity": capacity,
        "feasibility_errors": feasibility_errors,
        "stage1_storyline": storyline,
        "stage2_history_tracks": tracks,
        "stage2_candidate_slots": copy.deepcopy(candidate_slots),
        "stage3_matching_selection": {
            "quotas": selection["quotas"],
            "decisions": decisions,
            "search_truncated": selection["search_truncated"],
            "rejected": [
                {"id": x["id"], "slot_no": x["_slot_no"], "reason": x["reason"]}
                for x in selection["rejected_raw"]
            ],
            "slot_matches": selection["slot_matches"],
            "selected_ids": selection["selected_ids"],
            "rejected_count": len(selection["rejected_raw"]),
            "budget_ledger": selection["budget_ledger"],
            "branch_coverage_delta": selection["branch_coverage_delta"],
            "relations": selection["relations"],
        },
        "stage4_history_events": events,
        "stage4_memory_truth": truth,
        "eval_samples": {
            "memory_state_checks": checks,
            "independent_requests": ind_reqs,
            "cross_session_requests": cross_reqs,
        },
    }
    if sessions:
        sample["history_sessions"] = copy.deepcopy(sessions)
    sample["validation"] = validate_hierarchical_sample(sample)
    return sample
