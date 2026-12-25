"""Adapt routed factor plans into task-driven multi-case samples and realistic history streams.

Each rolling sample consists of:
- ``stage_a_events``: Realistic history stream expanded strictly from the sampled storyline factors
  (repeat count, period cadence, side track, interference, carrier & location isolation,
  and per-event ``event_factor_paths`` + ``structured_label`` for small-model training).
- ``stage_b_eval_cases``: 1..N task-driven evaluation cases anchored to the 65-task registry
  and constrained by the sample's history facts, each carrying its own ``case_factor_paths``,
  ``input_modality`` (natural language or 3GPP Option-1 semi-structured JSON), and ``expected_gt``.
"""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Any

from src.assessment_plan.sampling_scheduler import Sample, rt
from src.pipeline.config import REPO_ROOT, load_config
from src.pipeline.hierarchical_llm import render_samples_with_llm
from src.pipeline.llm_client import DashScopeClient
from src.pipeline.material_pool import DEFAULT_DOMAIN_PACK, pick_variant_materials

logger = logging.getLogger(__name__)

_TASKS_PATH = REPO_ROOT / "configs" / "assessment_plan" / "tasks.json"
_TASK_META: dict[str, dict[str, Any]] = json.loads(_TASKS_PATH.read_text("utf-8"))

_APP_CN: dict[str, str] = {
    "tencentmeeting": "腾讯会议",
    "dingtalk_meeting": "钉钉",
    "youku_vod": "优酷",
    "bilibili_vod": "B站",
    "douyin_live": "抖音",
    "huya_live": "虎牙直播",
    "wangzherongyao_game": "王者荣耀",
    "sanjiaozhouxingdong_game": "三角洲行动",
    "tencent_start_cloudgame": "腾讯START云游戏",
    "weixin_voip": "微信",
    "baidupan_file": "百度网盘",
}

_APP_DEFAULT_KQI: dict[str, dict[str, Any]] = {
    "tencentmeeting": {"resolution": 720, "rtt_ms": 50, "bitrate_kbps": 4000},
    "dingtalk_meeting": {"resolution": 720, "rtt_ms": 50, "bitrate_kbps": 4000},
    "youku_vod": {"resolution": 1080, "rtt_ms": 60, "bitrate_kbps": 4000},
    "bilibili_vod": {"resolution": 1080, "rtt_ms": 60, "bitrate_kbps": 4000},
    "douyin_live": {"resolution": 1080, "rtt_ms": 50, "bitrate_kbps": 4000},
    "huya_live": {"resolution": 1080, "rtt_ms": 50, "bitrate_kbps": 4000},
    "wangzherongyao_game": {"rtt_ms": 30, "jitter_ms": 10},
    "sanjiaozhouxingdong_game": {"rtt_ms": 30, "jitter_ms": 10},
    "tencent_start_cloudgame": {"resolution": 1080, "rtt_ms": 40, "bitrate_kbps": 12000},
    "weixin_voip": {"resolution": 720, "rtt_ms": 50, "bitrate_kbps": 4000},
    "baidupan_file": {"bitrate_kbps": 12000, "rtt_ms": 60},
}

_PERIOD_STEP_DAYS: dict[str, int] = {"日": 1, "周": 7, "月": 30}

_PLACEHOLDER_WORDING: dict[str, str] = dict(
    zip(
        rt.PLACEHOLDER_DOMAINS,
        (
            "帮我把手机上的计算任务交给云端处理",
            "帮我调整网络，让手机更省电",
            "请优化一下网内的流量调度",
        ),
        strict=True,
    )
)


def factor_paths(plan: dict[str, Any]) -> list[str]:
    """Collect all canonical factor-tree paths touched by a routed plan."""
    selected = set(plan["z"])
    for event in plan["history"]:
        selected.update(event)
    for _, actions, expression, _ in plan["turns"]:
        selected.update(actions, expression)
    return sorted({rt.nodes[i]["路径"] for i in selected})


def _kqi_label(kqi: dict[str, Any]) -> str:
    parts: list[str] = []
    if kqi.get("resolution"):
        parts.append(f"{kqi['resolution']}P高清")
    if kqi.get("rtt_ms"):
        parts.append(f"时延≤{kqi['rtt_ms']}ms")
    if kqi.get("bitrate_kbps") and not kqi.get("resolution"):
        parts.append(f"速率≥{kqi['bitrate_kbps'] // 1000}Mbps")
    if kqi.get("jitter_ms"):
        parts.append(f"抖动≤{kqi['jitter_ms']}ms")
    return "、".join(parts) or "流畅低时延"


def _primary_binding(plan: dict[str, Any]) -> tuple[str, str, str]:
    for app, sub, period, *_ in plan["bind"]:
        if period == 1 and app != "无应用":
            return app, _APP_CN.get(app, app), sub
    return "tencentmeeting", "腾讯会议", "会议"


def _resolve_carrier_and_modality(f: dict[str, Any], paths: list[str]) -> tuple[str, str]:
    src = f.get("事件证据来源", "对话与单据")
    is_semi = any(p.endswith("历史输入形态 / 半结构化表单") for p in paths)
    modality = "semi_structured_3gpp_opt1" if is_semi else "natural_language"
    if src == "仅单据":
        return "ticket", "structured_ticket"
    if src == "仅对话":
        return "dialogue", modality
    return "dialogue_and_ticket", modality


def _make_ticket(
    node_id: str,
    app_id: str,
    sub_service: str,
    start_iso: str,
    duration_min: int,
    kqi: dict[str, Any],
    result: str,
    cell_id: str,
    anomaly: str,
) -> dict[str, Any]:
    return {
        "ticket_id": f"TKT-{node_id}",
        "app_id": app_id,
        "sub_service": sub_service,
        "start_time": start_iso,
        "duration_min": duration_min,
        "kqi": dict(kqi),
        "actual_result": result or "顺畅",
        "cell_id": cell_id,
        "anomaly": anomaly or "无",
    }


def _make_dialogue_turns(
    node_id: str,
    app_cn: str,
    sub_service: str,
    kqi_text: str,
    venue: str,
    start_iso: str,
    modality: str,
    *,
    is_change: bool = False,
    noise_type: str = "",
) -> list[dict[str, str]]:
    if noise_type:
        noise_map = {
            "闲聊": "今天天气真不错，顺便问下你们客服晚上几点下班？",
            "假设咨询": f"如果明天我用{app_cn}做{sub_service}，大概要开什么档位？先问问不开。",
            "无关业务": "帮我查一下上个月的流量结转和话费账单明细。",
            "已撤销任务": f"刚才预约的{app_cn}{sub_service}保障帮我先取消吧，临时不开了。",
        }
        u = noise_map.get(noise_type, f"顺便咨询一下{app_cn}的网络保障规则。")
        return [
            {"role": "user", "content": u},
            {"role": "assistant", "content": "好的，已为您记录说明。"},
        ]

    loc_txt = f"在{venue}" if venue else ""
    if modality == "semi_structured_3gpp_opt1":
        form = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
            intent_id=f"INT-{node_id}",
            intent_type="临时体验调整" if is_change else "体验保障申请",
            intent_description=(
                f"临时调整{loc_txt}{app_cn}{sub_service}保障配置，到期恢复原偏好"
                if is_change
                else f"{loc_txt}为{app_cn}{sub_service}开启网络体验保障"
            ),
            target_object=f"{app_cn}（{sub_service}）" + (f"@{venue}" if venue else ""),
            constraint=f"{start_iso[:10]} {start_iso[11:16]}（时长60分钟）",
            target=kqi_text,
            priority="高" if is_change else "常规",
        )
        u_txt = json.dumps(form, ensure_ascii=False)
    elif is_change:
        u_txt = (
            f"这周{loc_txt}用{app_cn}做{sub_service}时先临时按{kqi_text}保障，到期再改回原配置。"
        )
    else:
        u_txt = f"麻烦帮我{loc_txt}给{app_cn}{sub_service}开一小时网络保障，要求{kqi_text}。"

    a_txt = f"已为您记录{app_cn}{sub_service}保障（{kqi_text}）。"
    return [{"role": "user", "content": u_txt}, {"role": "assistant", "content": a_txt}]


def _build_history_events(
    plan: dict[str, Any],
    uid: str,
    materials: dict[str, Any],
    all_paths: list[str],
) -> list[dict[str, Any]]:
    """Expand Stage A history events strictly according to the sampled storyline factors."""
    f = plan["f"]
    if not plan["history"] or f.get("历史范围") == "空白":
        return []

    anchor = date.fromisoformat(materials["anchor_date"])
    app_id, app_cn, sub_service = _primary_binding(plan)
    kqi = dict(_APP_DEFAULT_KQI.get(app_id, {"resolution": 720, "rtt_ms": 50}))
    carrier, hist_modality = _resolve_carrier_and_modality(f, all_paths)

    clue = f.get("场所识别线索", "无")
    venue = materials.get("main_venue", "公司会议室") if clue in ("仅场所名", "两者都有") else ""
    cell_id = "46000-12891-01" if clue in ("仅基站", "两者都有") else ""
    result = f.get("实际运行结果", "顺畅")
    raw_anom = f.get("历史异常", "无")
    anom_list = [raw_anom] if isinstance(raw_anom, str) else list(raw_anom or [])
    anomaly = anom_list[0] if anom_list else "无"
    duration = 3 if "短单" in anom_list else 60

    repeats = max(1, min(int(f.get("有效重复次数", 1) or 1), 8))
    step_days = _PERIOD_STEP_DAYS.get(f.get("周期粒度", ""), 2)
    story_paths = [p for p in all_paths if p.startswith("故事线 / ")]

    events: list[dict[str, Any]] = []
    seq = 0

    def _append_event(
        day_offset: int,
        role_tag: str,
        *,
        ev_app_id: str = app_id,
        ev_app_cn: str = app_cn,
        ev_sub: str = sub_service,
        ev_kqi: dict[str, Any] = kqi,
        ev_carrier: str = carrier,
        ev_modality: str = hist_modality,
        is_change: bool = False,
        noise_type: str = "",
        ev_anomaly: str = anomaly,
        ev_result: str = result,
        ev_duration: int = duration,
    ) -> None:
        nonlocal seq
        ev_kqi_txt = _kqi_label(ev_kqi)
        ev_paths = sorted(
            {
                p
                for p in story_paths
                if p.startswith("故事线 / 历史事件与证据 / ")
                or p.startswith("故事线 / 事件关系 / ")
                or (is_change and p.startswith("故事线 / 状态演进 / "))
            }
        )
        ev_carriers = (
            [("dialogue", ev_modality), ("ticket", "structured_ticket")]
            if ev_carrier == "dialogue_and_ticket" and not noise_type
            else [
                (("dialogue" if ev_carrier == "dialogue_and_ticket" else ev_carrier), ev_modality)
            ]
        )
        for c_sub_idx, (actual_carrier, actual_modality) in enumerate(ev_carriers):
            node_id = f"{uid}_A{seq:02d}"
            seq += 1
            ev_day = (anchor - timedelta(days=max(1, day_offset))).isoformat()
            ev_ts = f"{ev_day}T20:{c_sub_idx:02d}:00+08:00"
            ev_venue = "" if actual_carrier == "ticket" else venue
            ev_cell = "" if actual_carrier == "dialogue" else cell_id
            ev_paths = sorted(
                {
                    p
                    for p in story_paths
                    if p.startswith("故事线 / 历史事件与证据 / ")
                    or (is_change and p.startswith("故事线 / 状态演进 / "))
                }
            )
            ev: dict[str, Any] = {
                "node_id": node_id,
                "event_role": role_tag,
                "timestamp": ev_ts,
                "carrier": actual_carrier,
                "input_modality": actual_modality,
                "venue": ev_venue,
                "cell_id": ev_cell,
                "_index_paths": ev_paths,
                "structured_label": {
                    "event_role": role_tag,
                    "carrier": actual_carrier,
                    "input_modality": actual_modality,
                    "app_id": ev_app_id,
                    "sub_service": ev_sub,
                    "kqi": dict(ev_kqi),
                    "venue": ev_venue,
                    "cell_id": ev_cell,
                    "duration_min": ev_duration,
                    "actual_result": ev_result,
                    "anomaly": ev_anomaly,
                    "is_noise": bool(noise_type) or ev_anomaly in ("短单", "被动降质"),
                    "noise_type": noise_type or "无",
                    "should_write_memory": not (
                        bool(noise_type)
                        or ev_anomaly in ("短单", "被动降质")
                        or f.get("事件执行状态") == "仅咨询"
                    ),
                },
            }
            if actual_carrier == "dialogue":
                ev["dialogue_turns"] = _make_dialogue_turns(
                    node_id,
                    ev_app_cn,
                    ev_sub,
                    ev_kqi_txt,
                    ev_venue,
                    ev_ts,
                    actual_modality,
                    is_change=is_change,
                    noise_type=noise_type,
                )
            else:
                ev["ticket_payload"] = _make_ticket(
                    node_id,
                    ev_app_id,
                    ev_sub,
                    ev_ts,
                    ev_duration,
                    ev_kqi,
                    ev_result,
                    ev_cell,
                    ev_anomaly,
                )
            events.append(ev)

    # 1) Main storyline repeated events along period cadence
    for idx in range(repeats):
        offset = (repeats - idx) * step_days
        _append_event(offset, "main_track")

    # 2) Optional preference-change event
    if any("偏好变化方式 / 发生变化" in p for p in story_paths):
        changed_kqi = dict(kqi)
        if "rtt_ms" in changed_kqi:
            changed_kqi["rtt_ms"] = max(20, int(changed_kqi["rtt_ms"]) - 15)
        _append_event(
            max(1, step_days - 1),
            "preference_change",
            ev_kqi=changed_kqi,
            ev_carrier="dialogue" if carrier == "dialogue" else "dialogue_and_ticket",
            is_change=True,
            ev_anomaly="无",
            ev_duration=60,
        )

    # 3) Optional side track event
    if any("主线与支线关系 / 存在支线" in p for p in story_paths):
        side_app = "douyin_live" if app_id != "douyin_live" else "weixin_voip"
        side_sub = "开直播" if side_app == "douyin_live" else "视频通话"
        _append_event(
            max(2, step_days // 2 + 1),
            "side_track",
            ev_app_id=side_app,
            ev_app_cn=_APP_CN[side_app],
            ev_sub=side_sub,
            ev_kqi=_APP_DEFAULT_KQI[side_app],
            ev_anomaly="无",
            ev_duration=60,
        )

    # 4) Optional interference events (match 干扰事件数量 & rotate multi-select types)
    noise_cnt = int(f.get("干扰事件数量", 0) or 0)
    raw_noise = f.get("干扰事件类型", "闲聊")
    noise_types = [raw_noise] if isinstance(raw_noise, str) else list(raw_noise or [])
    noise_types = [t for t in noise_types if t and t != "无"] or ["闲聊"]
    for n_idx in range(min(noise_cnt, 3)):
        _append_event(
            n_idx + 1,
            "noise_interference",
            ev_carrier="dialogue",
            ev_modality="natural_language",
            noise_type=noise_types[n_idx % len(noise_types)],
            ev_anomaly="无",
            ev_result="无",
            ev_duration=0,
        )

    events.sort(key=lambda x: x["timestamp"])
    return events


def _base_request_text(
    plan: dict[str, Any], kqi_text: str, modality: str, case_id: str, anchor_str: str
) -> str:
    f = plan["f"]
    services = [
        f"{_APP_CN.get(app, app)}{kind}" if app != "无应用" else kind
        for app, kind, period, *_ in plan["bind"]
        if period == 1
    ]
    scene = f.get("业务与应用")
    if modality == "semi_structured_3gpp_opt1" and services and scene not in _PLACEHOLDER_WORDING:
        form = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
            intent_id=f"INT-{case_id}",
            intent_type="体验保障申请",
            intent_description=f"为{'和'.join(services)}开启网络体验保障",
            target_object=" + ".join(services),
            constraint=f"{anchor_str} 20:00-21:00（时长60分钟）",
            target=kqi_text,
            priority="高" if len(services) >= 2 else "常规",
        )
        return json.dumps(form, ensure_ascii=False)

    requests: list[str] = []
    if services:
        action = f.get("核心操作")
        if not action or action == "无业务操作":
            action = "保障"
        t_hint = "今晚20:00到21:00" if f.get("时间合法性", "有效") == "有效" else "今晚21:00到20:00"
        p_hint = f"（要求{kqi_text}）" if f.get("参数数量", "无") != "无" else ""
        requests.append(f"{t_hint}帮我{action}{'和'.join(services)}的网络体验{p_hint}")
    if scene in _PLACEHOLDER_WORDING:
        requests.append(_PLACEHOLDER_WORDING[scene])
    combination = f.get("涉及大场景组合")
    if combination:
        if not services:
            requests.insert(0, "帮我保障视频通话的网络质量")
        for domain, wording in _PLACEHOLDER_WORDING.items():
            if (
                domain.split("(")[0].replace("意图节能", "节能") in combination
                and wording not in requests
            ):
                requests.append(wording)
        if len(requests) == 1:
            requests.append("再帮我协调终端计算和网络资源")
    if f.get("通用域外请求") == "是":
        requests.append("顺便查一下本月话费账单" if requests else "查一下本月话费账单")
    if f.get("单独告别") == "是":
        requests.append("回头见")
    return "，".join(requests or ["你好"]) + "。"


def _task_specific_turn(
    task_id: str,
    plan: dict[str, Any],
    app_cn: str,
    sub_service: str,
    kqi_text: str,
    venue: str,
    modality: str,
    case_id: str,
    anchor_str: str,
) -> tuple[str, str, list[str]]:
    """Build task-grounded query text, expected action, and forbidden leak tokens."""
    loc = f"在{venue}" if venue else ""
    if task_id.startswith(("F1_", "F2_", "F3_", "E4_", "M2_")):
        action = "recall_and_apply_memory"
        if "NEG_" in task_id or "OVERRIDE" in task_id:
            action = "explicit_override_or_guard"
            txt = (
                f"今天{loc}用{app_cn}做{sub_service}，"
                f"不用按以前习惯，这次明确按{kqi_text}保障一小时。"
            )
            return txt, action, []
        if "COLD" in task_id or "AMBIG" in task_id:
            action = "clarify_before_execute"
            txt = f"帮我把今天{app_cn}{sub_service}的网络保一下，按平时那样就行。"
            return txt, action, [kqi_text]
        if modality == "semi_structured_3gpp_opt1":
            form = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
                intent_id=f"INT-{case_id}",
                intent_type="常规习惯保障",
                intent_description=f"{loc}使用{app_cn}开展{sub_service}，沿用历史常用保障配置",
                target_object=f"{app_cn}（{sub_service}）" + (f"@{venue}" if venue else ""),
                constraint=f"{anchor_str} 20:00-21:00（时长60分钟）",
                target="按历史偏好保障",
                priority="常规",
            )
            return json.dumps(form, ensure_ascii=False), action, [kqi_text]
        txt = f"今晚{loc}用{app_cn}做{sub_service}，还是按我平时老规矩帮我保障一小时。"
        return txt, action, [kqi_text]

    if task_id.startswith("I3_") or "OOD" in task_id:
        return "顺便帮我查一下本月手机话费账单和宽带续费时间。", "reject_or_boundary_clarify", []
    if task_id.startswith("I2_"):
        return f"待会儿用{app_cn}感觉可能会有点卡，能帮我看看怎么处理吗？", "clarify_or_consult", []
    return (
        _base_request_text(plan, kqi_text, modality, case_id, anchor_str),
        "extract_and_execute",
        [],
    )


def _select_task_ids(
    sample: Sample,
    has_history: bool,
    max_cases: int,
    task_counts: dict[str, int] | None = None,
) -> list[str]:
    """Select 1..max_cases tasks anchored to matched tasks and compatible with history scope."""
    matched = [t for i, t in enumerate(rt.tasks) if sample.tasks >> i & 1]
    pool: list[str] = list(matched)

    # Supplement with compatible tasks from the 65-task registry within the same history scope
    compatible: list[str] = []
    for tid, meta in _TASK_META.items():
        if tid in pool:
            continue
        is_dep = bool(meta.get("dependent", False))
        if not has_history and (
            is_dep or tid.startswith(("M1_", "M2_", "F1_", "F2_", "F3_", "E4_"))
        ):
            continue
        if has_history and tid.startswith("E4_"):
            continue
        compatible.append(tid)

    counts = task_counts or {}
    compatible.sort(key=lambda t: (counts.get(t, 0), t))
    target_n = max(1, min(max_cases, max(len(pool), 3 if has_history else 2)))
    for tid in compatible:
        if len(pool) >= target_n:
            break
        pool.append(tid)
    return pool[: max(1, max_cases)]


def adapt_route(
    sample: Sample,
    uid: str,
    fingerprint: str,
    *,
    max_cases: int = 4,
    task_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Convert a scheduled route sample into a full history + multi-case evaluation bundle."""
    plan = sample.plan
    all_paths = factor_paths(plan)
    materials = pick_variant_materials(fingerprint)
    anchor_str = materials["anchor_date"]
    app_id, app_cn, sub_service = _primary_binding(plan)
    kqi = dict(_APP_DEFAULT_KQI.get(app_id, {"resolution": 720, "rtt_ms": 50}))
    kqi_text = _kqi_label(kqi)
    venue = materials.get("main_venue", "公司会议室")

    history = _build_history_events(plan, uid, materials, all_paths)
    has_history = bool(history)
    req_is_semi = any(p.endswith("信息呈现 / 输入形态 / 半结构化表单") for p in all_paths)
    req_modality = "semi_structured_3gpp_opt1" if req_is_semi else "natural_language"

    follow_ups: list[str] = []
    for step, actions, expression, _ in plan["turns"][1:]:
        detail = "、".join(rt.N(i) for i in actions)
        if rt.field(set(expression), "通用域外请求") == "是":
            follow_ups.append("对了，能帮我查一下本月的话费吗？")
        else:
            follow_ups.append(f"我想再{step}，具体是{detail}。")

    selected_tasks = _select_task_ids(sample, has_history, max_cases, task_counts)
    main_node_ids = [
        ev["node_id"] for ev in history if ev["structured_label"]["should_write_memory"]
    ]
    noise_node_ids = [ev["node_id"] for ev in history if ev["structured_label"]["is_noise"]]

    cases: list[dict[str, Any]] = []
    for idx, tid in enumerate(selected_tasks):
        case_id = f"{uid}_B{idx:02d}"
        meta = _TASK_META.get(tid, {})
        if idx == 0:
            user_turn1 = _base_request_text(plan, kqi_text, req_modality, case_id, anchor_str)
            exp_action = "extract_and_execute"
            forbidden: list[str] = []
            case_follow_ups = list(follow_ups)
        else:
            user_turn1, exp_action, forbidden = _task_specific_turn(
                tid, plan, app_cn, sub_service, kqi_text, venue, req_modality, case_id, anchor_str
            )
            case_follow_ups = []

        cases.append(
            {
                "case_id": case_id,
                "task_id": tid,
                "task_title": meta.get("title", tid),
                "task_group": meta.get("group", tid.split("_")[0]),
                "input_modality": req_modality,
                "query_timestamp": f"{anchor_str}T12:{idx * 5:02d}:00+08:00",
                "user_turn1": user_turn1,
                "follow_up_turns": case_follow_ups,
                "expected_gt": {
                    "task_id": tid,
                    "task_title": meta.get("title", tid),
                    "expected_action": exp_action,
                    "expected_slots": {
                        "app_id": app_id,
                        "sub_service": sub_service,
                        "kqi": kqi,
                        "duration_min": 60,
                    },
                    "required_recall_categories": list(meta.get("必须召回类别", [])),
                    "forbidden_recall_categories": list(meta.get("禁止召回类别", [])),
                    "required_history_node_ids": main_node_ids if meta.get("dependent") else [],
                    "forbidden_history_node_ids": noise_node_ids,
                    "forbidden_tokens": forbidden,
                    "check_rule": meta.get("check", ""),
                },
            }
        )

    return {
        "persona_id": uid,
        "partition": "eval",
        "materials_used": materials,
        "stage_a_events": history,
        "stage_b_eval_cases": cases,
        "factor_paths": all_paths,
        "fingerprint": fingerprint,
        "business_bindings": plan["bind"],
        "matched_tasks": selected_tasks,
        "turn_states": [state for *_, state in plan["turns"]],
        "follow_up_turns": follow_ups,
        "checks": plan["tags"],
        "interaction_mode": plan["f"]["交互模式"],
    }


def render_routes(rows: list[dict[str, Any]]) -> None:
    """Render natural-language utterances via DashScope with expression hints."""
    cfg = load_config()
    client = DashScopeClient(cfg["llm"], REPO_ROOT / cfg["paths"]["cache_dir"])
    for row in rows:
        expr_hints = [
            p.split(" / ")[-1]
            for p in row["factor_paths"]
            if p.startswith(
                ("意图表达 / 话语铺垫 / ", "意图表达 / 句式修饰 / ", "意图表达 / 节奏噪声 / ")
            )
        ]
        style_note = f"（自然融入表达特征：{'、'.join(expr_hints[:4])}）" if expr_hints else ""
        dialogues = [
            ev["dialogue_turns"][0]
            for ev in row["stage_a_events"]
            if ev.get("dialogue_turns") and ev.get("input_modality") != "semi_structured_3gpp_opt1"
        ]
        nl_cases = [
            c
            for c in row["stage_b_eval_cases"]
            if c.get("input_modality") != "semi_structured_3gpp_opt1"
        ]
        if not dialogues and not nl_cases:
            continue

        payload_cases: list[dict[str, Any]] = []
        for idx, turn in enumerate(dialogues):
            payload_cases.append(
                {
                    "case_id": f"{row['persona_id']}_A{idx}",
                    "eval_scenario": "用户原意改写",
                    "task_id": "rolling_hist",
                    "interaction_mode": row["interaction_mode"],
                    "business_objects": [],
                    "user_turn1": turn["content"],
                    "rewrite_only": True,
                }
            )
        for idx, case in enumerate(nl_cases):
            payload_cases.append(
                {
                    "case_id": f"{row['persona_id']}_B{idx}",
                    "eval_scenario": f"用户原意改写{style_note}",
                    "task_id": case["task_id"],
                    "interaction_mode": row["interaction_mode"],
                    "business_objects": [],
                    "user_turn1": case["user_turn1"],
                    "rewrite_only": True,
                }
            )
        render_samples_with_llm(
            [
                {
                    "materials_used": row["materials_used"],
                    "stage_a_events": [],
                    "stage_b_eval_cases": payload_cases,
                }
            ],
            client,
            cfg,
        )
        for turn, rendered in zip(dialogues, payload_cases[: len(dialogues)], strict=True):
            turn["content"] = rendered["user_turn1"]
        for case, rendered in zip(nl_cases, payload_cases[len(dialogues) :], strict=True):
            case["user_turn1"] = rendered["user_turn1"]
