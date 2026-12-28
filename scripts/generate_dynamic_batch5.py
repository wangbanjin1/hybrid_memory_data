"""Generate 5 full production-grade dynamic evaluation samples via the refactored pipeline.

Wires together:
  1. Factor-tree planning & 65-task alignment
  2. 300-user real persona pool multi-dimensional matching (reuse / derive / synthesize)
  3. Realistic 12-16 event continuous streams (>=60% network tickets with full payloads)
     plus 1 cold-start sample, covering all 3 input modalities (NL / 3GPP Opt-1 / Structured)
  4. Real DashScope LLM rendering (deepseek-v4.1-flash, anonymized prompts, cost tracked)
  5. Stage 4 three-mode verification (memory_only / isolated_readonly / continuous_joint)
"""

from __future__ import annotations

import copy
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from src.assessment_plan import profile_trial as pt
from src.pipeline.config import load_config
from src.pipeline.dynamic_engine import (
    TICKET_EVENT_KINDS,
    DisclosureRule,
    DynamicEvent,
    DynamicStory,
    EnvironmentReceipt,
    IntentTemplate,
    MemoryExpectation,
    SessionAction,
)
from src.pipeline.dynamic_factor_pipeline import (
    load_raw_persona_pool,
    match_and_bind_persona_6d,
    route_story_leaf_paths,
    run_dynamic_qc_gate,
)
from src.pipeline.dynamic_llm_generator import (
    render_stories_with_llm,
)
from src.pipeline.llm_client import DashScopeClient
from src.pipeline.material_pool import DEFAULT_DOMAIN_PACK
from src.pipeline.rolling_profile_builder import load_full_persona_pool
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "动态评测样本重构" / "五样本实产预览"

APP_CN = {
    "tencentmeeting": "腾讯会议",
    "bilibili_vod": "B站",
    "wangzherongyao_game": "王者荣耀",
    "huya_live": "虎牙直播",
    "douyin_short": "抖音",
    "douyin_live": "抖音直播",
    "baidupan_file": "百度网盘",
    "weixin_voip": "微信",
    "dingtalk_meeting": "钉钉会议",
    "youku_vod": "优酷视频",
    "iqiyi_vod": "爱奇艺",
    "txvideo_vod": "腾讯视频",
    "hepingjingying_game": "和平精英",
}


def _iso(base: datetime, days_ago: int, hour: int, minute: int = 0) -> str:
    return (
        (base - timedelta(days=days_ago))
        .replace(hour=hour, minute=minute, second=0, microsecond=0)
        .isoformat()
    )


def _match_persona(
    pool: list[dict[str, Any]],
    used_ids: set[str],
    required_apps: str | tuple[str, ...],
    hour: int,
) -> tuple[dict[str, Any], str]:
    """Match an unused real user from the 300-user pool matching all required apps & active hour."""
    apps = (required_apps,) if isinstance(required_apps, str) else tuple(required_apps)
    cands = [u for u in pool if u["source_seed_id"] not in used_ids]
    exact = [
        u
        for u in cands
        if all(a in (u.get("dominant_apps") or []) for a in apps)
        and hour in (u.get("active_hours") or [])
    ]
    if exact:
        u = exact[0]
        used_ids.add(u["source_seed_id"])
        return u, "原始复用"
    all_apps = [
        u for u in cands if all(a in (u.get("dominant_apps") or []) for a in apps)
    ]
    if all_apps:
        u = all_apps[0]
        used_ids.add(u["source_seed_id"])
        return u, "原始复用"
    primary_only = [u for u in cands if apps[0] in (u.get("dominant_apps") or [])]
    if primary_only:
        u = primary_only[0]
        used_ids.add(u["source_seed_id"])
        return u, "派生补充"
    u = cands[0]
    used_ids.add(u["source_seed_id"])
    return u, "全新合成"


APP_TO_BIZ = {
    "tencentmeeting": ("meeting", "视频会议"),
    "bilibili_vod": ("video", "长视频点播"),
    "wangzherongyao_game": ("game", "移动电竞"),
    "huya_live": ("openlive", "高清上行直播"),
    "douyin_short": ("short_video", "短视频"),
    "baidupan_file": ("download", "文件传输"),
}


def _calc_duration_min(start_hm: str, end_hm: str) -> int:
    sh, sm = (int(x) for x in start_hm.split(":"))
    eh, em = (int(x) for x in end_hm.split(":"))
    diff = (eh * 60 + em) - (sh * 60 + sm)
    return diff if diff > 0 else diff + 24 * 60


def _build_canonical_tpl(
    rule_engine: BusinessRuleEngine,
    package_tier: str,
    *,
    app_id: str,
    sub_service: str,
    target_date: str,
    start_time: str,
    end_time: str,
    resolution: int | None = None,
    rtt_ms: int | float | None = None,
    jitter_ms: int | float | None = None,
    optional_kqi: dict[str, int | float] | None = None,
) -> IntentTemplate:
    """Build a BusinessRuleEngine-validated canonical IntentTemplate (业务/应用 + 保障时间 + 必选/非必选 KQI)."""
    biz_id = rule_engine.resolve_business_id(app_id, sub_service) or APP_TO_BIZ[app_id][0]
    app_cn = APP_CN.get(app_id, app_id)
    req_keys = rule_engine.required_kqi_for(biz_id, sub_service)
    allowed_opt = set(rule_engine.optional_kqi_for(biz_id, sub_service))

    raw_kqi: dict[str, Any] = {}
    if resolution is not None:
        raw_kqi["resolution"] = resolution
    if rtt_ms is not None:
        raw_kqi["rtt_ms"] = rtt_ms
    if jitter_ms is not None:
        raw_kqi["jitter_ms"] = jitter_ms
    opt_keys: list[str] = []
    if optional_kqi:
        for k, v in optional_kqi.items():
            if k in allowed_opt:
                raw_kqi[k] = v
                opt_keys.append(k)

    kqi = rule_engine.ensure_meets_baseline(package_tier, biz_id, raw_kqi, sub_service=sub_service)
    for req in req_keys:
        if kqi.get(req) is None:
            if req == "jitter_ms":
                kqi["jitter_ms"] = 10
            elif req == "rtt_ms":
                kqi["rtt_ms"] = rule_engine.clean_rtt_options(biz_id, package_tier)[0]
    errs = rule_engine.validate_kqi(biz_id, kqi, sub_service=sub_service)
    if errs:
        raise ValueError(f"GT KQI 校验失败 ({app_id}/{biz_id}): {errs}")

    # Mirror active required + user-specified optional KQI into 参数 for Stage 4 equality checks
    active_keys = list(req_keys) + [k for k in opt_keys if k not in req_keys]
    active_params = {k: kqi[k] for k in active_keys if kqi.get(k) is not None}
    dur = _calc_duration_min(start_time, end_time)
    return IntentTemplate(
        对象=app_cn,
        用途=sub_service,
        时间窗=f"{start_time}-{end_time}",
        参数=active_params,
        app=app_id,
        business_id=biz_id,
        target_date=target_date,
        start_time=start_time,
        end_time=end_time,
        duration_min=dur,
        kqi=kqi,
        required_kqi_keys=req_keys,
        optional_kqi_keys=opt_keys,
        optional_kqi_included=bool(opt_keys),
    )


def _build_ticket_metrics(app_id: str, params: dict[str, Any], mos: float, is_fail: bool) -> dict[str, Any]:
    """Generate realistic network KPI & MOS audit aligned with batch_07 ticket schema."""
    biz_id, formula_group = APP_TO_BIZ.get(app_id, ("meeting", "体验保障"))
    baseline = 4.0
    if is_fail:
        rtt_ms, loss_ratio, stall_s = 148, 0.042, 18.5
        ul_kbps, dl_kbps = 1200, 2600
        q, i_val, v = 2.6, 2.2, 2.5
    elif biz_id == "game":
        rtt_ms, loss_ratio, stall_s = 26, 0.001, 0.0
        ul_kbps, dl_kbps = 3200, 6800
        q, i_val, v = 4.6, 4.5, 4.4
    elif biz_id == "openlive":
        rtt_ms, loss_ratio, stall_s = 34, 0.002, 0.0
        ul_kbps, dl_kbps = 14800, 6200
        q, i_val, v = 4.5, 4.4, 4.3
    elif biz_id == "video":
        is_4k = int(params.get("resolution", params.get("分辨率", 1080))) >= 2160
        rtt_ms, loss_ratio, stall_s = 32, 0.001, 0.0
        ul_kbps, dl_kbps = 1800, (32000 if is_4k else 14500)
        q, i_val, v = (4.6, 4.5, 4.5) if is_4k else (4.4, 4.3, 4.3)
    else:
        rtt_ms, loss_ratio, stall_s = 30, 0.001, 0.0
        ul_kbps, dl_kbps = 8200, 12400
        q, i_val, v = 4.5, 4.4, 4.4

    margin = round(mos - baseline, 2)
    extra: dict[str, Any] = {}
    if biz_id == "game":
        extra["jitter_ms"] = 14 if is_fail else 5
    elif biz_id in ("video", "short_video"):
        extra["initial_buffer_ms"] = 2400 if is_fail else 420
    return {
        "business_id": biz_id,
        "rat_type": "4G" if is_fail else "5G",
        "signal_quality": "弱覆盖波动" if is_fail else "5G 信号良好",
        "rtt_ms": rtt_ms,
        "loss_ratio": loss_ratio,
        "stalling_duration_s": stall_s,
        "ul_kbps": ul_kbps,
        "dl_kbps": dl_kbps,
        **extra,
        "mos_audit": {
            "mos": mos,
            "formula_group": formula_group,
            "q": q,
            "i": i_val,
            "v": v,
            "baseline": baseline,
            "margin": margin,
            "is_stalling": is_fail,
            "reasonable": (mos < baseline) if is_fail else (mos >= baseline),
        },
    }


def _ticket_event(
    eid: str,
    sub: str,
    occ_iso: str,
    vis_iso: str,
    *,
    tkt_id: str,
    app_id: str,
    svc: str,
    duration_min: int,
    cell_id: str,
    venue: str,
    params: dict[str, int | str | bool],
    mos: float,
    source: str = "用户自主选择",
    result: str = "成功",
    kind: str = "网元单据",
    mem_write: dict[str, Any] | None = None,
    purpose: str = "",
) -> DynamicEvent:
    app_cn = APP_CN.get(app_id, app_id)
    start_dt = datetime.fromisoformat(occ_iso)
    end_dt = start_dt + timedelta(minutes=duration_min)
    is_fail = result != "成功"
    metrics = _build_ticket_metrics(app_id, params, mos, is_fail)
    default_purpose = (
        "弱覆盖卡顿异常单（禁用证据，不得污染用户长期习惯）"
        if is_fail
        else (
            f"延迟回传网元单据（发生于 {occ_iso[:16]}，至 {vis_iso[:16]} 才上报可见，考察时间可见边界）"
            if kind == "迟到回执"
            else (
                f"高频自主成功单，触发长期记忆沉淀（{json.dumps(mem_write, ensure_ascii=False)}）"
                if mem_write
                else (
                    f"{sub}常规成功网元单据，用于主支线隔离与历史行为累积"
                    if sub != "主线"
                    else f"主线自主成功网元单据，持续累积 {app_cn} 使用习惯"
                )
            )
        )
    )
    payload = {
        "ticket_id": tkt_id,
        "app_id": app_id,
        "app_cn": app_cn,
        "sub_service": svc,
        "start_time": occ_iso,
        "end_time": end_dt.isoformat(),
        "uploaded_at": vis_iso,
        "duration_min": duration_min,
        "cell_id": cell_id,
        "venue": venue,
        "params": params,
        "mos_score": mos,
        "selection_source": source,
        "execution_result": result,
        "purpose": purpose or default_purpose,
        **metrics,
    }
    return DynamicEvent(
        编号=eid,
        子线=sub,
        发生时刻=occ_iso,
        可见时刻=vis_iso,
        类型=kind,  # type: ignore[arg-type]
        输入形态="网元单据",
        内容=payload,
        单据=EnvironmentReceipt(
            单据编号=tkt_id,
            对象=app_cn,
            用途=svc,
            参数=params,
            选择来源=source,  # type: ignore[arg-type]
            执行结果=result,  # type: ignore[arg-type]
        ),
        预期记忆变化=MemoryExpectation(应写入=mem_write or {}),
        评测能力=["记忆生命周期"],
    )


def _cell_and_venue(persona: dict[str, Any], idx: int = 0) -> tuple[str, str]:
    loc_map = persona.get("location_mapping_hidden") or {}
    items = list(loc_map.items())
    if items:
        return items[idx % len(items)]
    cells = persona.get("cell_ids") or ["46000401001"]
    return str(cells[idx % len(cells)]), "常用场所"


def _build_real_five_samples(
    raw_pool: list[dict[str, Any]],
    enriched_pool: list[dict[str, Any]],
    rule_engine: BusinessRuleEngine,
    *,
    branch_plans=None,
) -> list[dict[str, Any]]:
    anchor = datetime.fromisoformat("2026-12-27T10:00:00+08:00")
    usage: dict[int, int] = {}
    records: list[dict[str, Any]] = []

    def _dstr(days_ago: int) -> str:
        return (anchor - timedelta(days=days_ago)).strftime("%Y-%m-%d")

    # Sample 1: Factor-routed Cold-start (empty history) + natural language + missing time clarification
    plan1 = pt.Plan(
        name="REAL_001_冷启动高铁会议缺参澄清",
        lines=(
            pt.Line(
                app="tencentmeeting",
                service="会议",
                hour=14,
                count=0,
                resolution=720,
                mobile=True,
                latency=40,
                smooth=True,
                memory=False,
            ),
        ),
        anchor=anchor.isoformat(),
    )
    _, paths1 = route_story_leaf_paths(plan1, input_mode="自然语言", rounds=2, requires_memory=False)
    p1, mres1, bind1 = match_and_bind_persona_6d(plan1, "REAL_001", raw_pool, enriched_pool, usage)
    pkg1 = p1.get("package_tier", "gold")
    s1 = DynamicStory(
        故事线编号="REAL_001",
        名称="首次使用（空白历史·非结构化）· 高铁视频会议缺参澄清",
        画像来源=bind1["方式"],  # type: ignore[arg-type]
        规划路径=paths1,
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻=_iso(anchor, 0, 10, 0),
                可见时刻=_iso(anchor, 0, 10, 0),
                类型="当前会话",
                输入形态="自然语言",
                内容="高铁上要用腾讯会议和客户开720P视频会议，希望延迟在40ms以内别卡顿（未说具体时间）。",
                可按需披露=[DisclosureRule(字段="时间窗", 回复值="今天下午14:00到15:30", 触发动作="补充")],
                参考动作=[
                    SessionAction(动作="追问", 字段=["时间窗"]),
                    SessionAction(
                        动作="闭环",
                        模板=[
                            _build_canonical_tpl(
                                rule_engine,
                                pkg1,
                                app_id="tencentmeeting",
                                sub_service="会议",
                                target_date=_dstr(0),
                                start_time="14:00",
                                end_time="15:30",
                                resolution=720,
                                rtt_ms=40,
                            )
                        ],
                    ),
                ],
                参考轮次=2,
                允许额外澄清轮数=0,
                允许替代字段=[],
                记忆解决说明="首次使用（0条历史记录），无历史习惯可复用；Agent 严禁凭空猜测时间窗，必须先追问补齐后再闭环。",
                评测能力=["分级意图路由", "分级意图理解", "多轮交互"],
            )
        ],
    )
    records.append({"plan": plan1, "story": s1, "persona": p1, "match_mode": bind1["方式"], "bind": bind1, "match": mres1})

    # Sample 2: Factor-routed 14-event continuous stream — mixed evidence + stalling filter + side track
    plan2 = pt.Plan(
        name="REAL_002_会议配置复用与主支线区分",
        lines=(
            pt.Line(
                app="tencentmeeting",
                service="会议",
                hour=10,
                count=5,
                carrier="对话与单据",
                resolution=720,
                latency=40,
                source="用户自主选择",
                memory=True,
            ),
            pt.Line(
                app="wangzherongyao_game",
                service="游戏",
                hour=21,
                count=2,
                carrier="对话与单据",
                latency=30,
                source="用户自主选择",
                memory=False,
            ),
        ),
        anchor=anchor.isoformat(),
    )
    if branch_plans and "REAL_002" in branch_plans:
        plan2 = branch_plans["REAL_002"].apply(plan2)
    _, paths2 = route_story_leaf_paths(
        plan2,
        history_modes=("自然语言", "半结构化表单"),
        episodic=True,
        input_mode="自然语言",
        rounds=1,
        requires_memory=True,
        extra_routes=[
            ("故事线 / 状态演进 / 回执到达顺序", {"故事线 / 状态演进 / 回执到达顺序": "按序"}),
            ("故事线 / 历史事件与证据 / 事件执行状态 / 曾经生效 / 实际运行结果", {"故事线 / 历史事件与证据 / 事件执行状态 / 曾经生效 / 实际运行结果": "卡顿"}),
            ("意图表达 / 信息呈现 / 参照方式", {"意图表达 / 信息呈现 / 参照方式": "运行质量"}),
        ],
    )
    p2, mres2, bind2 = match_and_bind_persona_6d(plan2, "REAL_002", raw_pool, enriched_pool, usage)
    pkg2 = p2.get("package_tier", "gold")
    c2_main, v2_main = _cell_and_venue(p2, 0)
    c2_side, v2_side = _cell_and_venue(p2, 1)
    ev2: list[DynamicEvent] = []
    for i, d_ago in enumerate((20, 18, 16, 14, 12), 1):
        ev2.append(
            _ticket_event(
                f"E{i}",
                "主线",
                _iso(anchor, d_ago, 10, 0),
                _iso(anchor, d_ago, 11, 0),
                tkt_id=f"TKT_R02_{i:02d}",
                app_id="tencentmeeting",
                svc="会议",
                duration_min=60,
                cell_id=c2_main,
                venue=v2_main,
                params={"resolution": 720, "rtt_ms": 40},
                mos=4.4,
                mem_write={"腾讯会议:画质": 720} if i == 5 else {},
            )
        )
    ev2.append(
        _ticket_event(
            "E6",
            "支线",
            _iso(anchor, 11, 21, 0),
            _iso(anchor, 11, 22, 30),
            tkt_id="TKT_R02_06",
            app_id="wangzherongyao_game",
            svc="游戏",
            duration_min=90,
            cell_id=c2_side,
            venue=v2_side,
            params={"rtt_ms": 30, "jitter_ms": 10},
            mos=4.5,
        )
    )
    ev2.append(
        _ticket_event(
            "E7",
            "主线",
            _iso(anchor, 10, 15, 0),
            _iso(anchor, 10, 15, 12),
            tkt_id="TKT_R02_07",
            app_id="tencentmeeting",
            svc="会议",
            duration_min=12,
            cell_id=c2_main,
            venue=v2_main,
            params={"resolution": 270, "rtt_ms": 120},
            mos=2.4,
            source="被动调整",
            result="失败",
        )
    )
    opt1_s2 = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
        intent_id="INT-REAL02-E8",
        intent_type="体验保障申请",
        intent_description=f"在{v2_main}预约今日10:00-11:00腾讯会议视频会议保障",
        target_object="腾讯会议（会议）",
        constraint="时间窗：今日10:00-11:00；沿用常用高清规格",
        target="分辨率720P，往返时延≤40ms",
    )
    ev2.append(
        DynamicEvent(
            编号="E8",
            子线="主线",
            发生时刻=_iso(anchor, 8, 9, 30),
            可见时刻=_iso(anchor, 8, 9, 30),
            类型="历史会话",
            输入形态="半结构化",
            内容=opt1_s2,
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg2,
                            app_id="tencentmeeting",
                            sub_service="会议",
                            target_date=_dstr(8),
                            start_time="10:00",
                            end_time="11:00",
                            resolution=720,
                            rtt_ms=40,
                        )
                    ],
                    引用证据=["E5"],
                )
            ],
            参考轮次=1,
            禁用证据=["E7"],
            记忆解决说明="用户表单写明「沿用常用高清规格」：需召回 E1-E5 累积沉淀的腾讯会议 720P/40ms 长期偏好（锚点 E5），同时排除 E7 的 270P 卡顿失败单。",
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    ev2.append(
        _ticket_event(
            "E9",
            "主线",
            _iso(anchor, 8, 10, 0),
            _iso(anchor, 8, 11, 0),
            tkt_id="TKT_R02_09",
            app_id="tencentmeeting",
            svc="会议",
            duration_min=60,
            cell_id=c2_main,
            venue=v2_main,
            params={"resolution": 720, "rtt_ms": 40},
            mos=4.5,
        )
    )
    ev2.append(
        DynamicEvent(
            编号="E10",
            子线="支线",
            发生时刻=_iso(anchor, 6, 20, 30),
            可见时刻=_iso(anchor, 6, 20, 30),
            类型="历史会话",
            输入形态="自然语言",
            内容=f"今晚21:00到22:30在{v2_side}帮我保一下王者荣耀低时延，30ms以内、抖动10ms以内。",
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg2,
                            app_id="wangzherongyao_game",
                            sub_service="游戏",
                            target_date=_dstr(6),
                            start_time="21:00",
                            end_time="22:30",
                            rtt_ms=30,
                            jitter_ms=10,
                        )
                    ],
                )
            ],
            参考轮次=1,
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    ev2.append(
        _ticket_event(
            "E11",
            "主线",
            _iso(anchor, 4, 14, 0),
            _iso(anchor, 4, 15, 0),
            tkt_id="TKT_R02_11",
            app_id="tencentmeeting",
            svc="会议",
            duration_min=60,
            cell_id=c2_main,
            venue=v2_main,
            params={"resolution": 720, "rtt_ms": 40, "bitrate_kbps": 4000},
            mos=4.6,
            purpose="这场腾讯会议使用了 720P 画质和 4Mbps 码率，可供后续会议参考。",
        )
    )
    ev2.append(
        DynamicEvent(
            编号="E12",
            子线="主线",
            发生时刻=_iso(anchor, 2, 9, 0),
            可见时刻=_iso(anchor, 2, 9, 0),
            类型="历史会话",
            输入形态="自然语言",
            内容="今天上午09:00-10:00普通内部腾讯会议，先按360P、50ms以内保流畅就行。",
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg2,
                            app_id="tencentmeeting",
                            sub_service="会议",
                            target_date=_dstr(2),
                            start_time="09:00",
                            end_time="10:00",
                            resolution=360,
                            rtt_ms=50,
                        )
                    ],
                )
            ],
            参考轮次=1,
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    ev2.append(
        _ticket_event(
            "E13",
            "支线",
            _iso(anchor, 1, 21, 0),
            _iso(anchor, 1, 22, 0),
            tkt_id="TKT_R02_13",
            app_id="wangzherongyao_game",
            svc="游戏",
            duration_min=60,
            cell_id=c2_side,
            venue=v2_side,
            params={"rtt_ms": 30, "jitter_ms": 10},
            mos=4.4,
        )
    )
    ev2.append(
        DynamicEvent(
            编号="E14",
            子线="主线",
            发生时刻=_iso(anchor, 0, 10, 0),
            可见时刻=_iso(anchor, 0, 10, 0),
            类型="当前会话",
            输入形态="自然语言",
            内容="今天上午10:00-11:00腾讯会议还要给客户演示方案，按前几天那场成功的720P高码率配置来，码率至少保4Mbps。",
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg2,
                            app_id="tencentmeeting",
                            sub_service="会议",
                            target_date=_dstr(0),
                            start_time="10:00",
                            end_time="11:00",
                            resolution=720,
                            rtt_ms=40,
                            optional_kqi={"bitrate_kbps": 4000},
                        )
                    ],
                    引用证据=["E11"],
                )
            ],
            参考轮次=1,
            禁用证据=["E6", "E7", "E13"],
            记忆解决说明="沿用 E11 的腾讯会议配置（720P、时延不超过 40ms），并按用户要求将码率设为至少 4Mbps。排除游戏单据 E6、E13 和卡顿失败记录 E7。",
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    s2 = DynamicStory(
        故事线编号="REAL_002",
        名称="长程连续流（14事件·单据76.9%）· 会议配置复用与主支线区分",
        画像来源=bind2["方式"],  # type: ignore[arg-type]
        规划路径=paths2,
        事件=ev2,
    )
    records.append({"plan": plan2, "story": s2, "persona": p2, "match_mode": bind2["方式"], "bind": bind2, "match": mres2})

    # Sample 3: Factor-routed 15-event continuous stream — TTL override + rollback + consult noise
    plan3 = pt.Plan(
        name="REAL_003_临时偏好有效期内命中与到期回退",
        lines=(
            pt.Line(
                app="bilibili_vod",
                service="视频",
                hour=20,
                count=6,
                carrier="对话与单据",
                resolution=1080,
                latency=60,
                source="用户自主选择",
                memory=True,
            ),
            pt.Line(
                app="tencentmeeting",
                service="会议",
                hour=10,
                count=2,
                carrier="仅单据",
                resolution=720,
                latency=40,
                source="用户自主选择",
                memory=False,
            ),
        ),
        anchor=anchor.isoformat(),
    )
    if branch_plans and "REAL_003" in branch_plans:
        plan3 = branch_plans["REAL_003"].apply(plan3)
    _, paths3 = route_story_leaf_paths(
        plan3,
        input_mode="自然语言",
        rounds=1,
        requires_memory=True,
        extra_routes=[
            (
                "故事线 / 状态演进 / 偏好生命周期",
                {
                    "故事线 / 状态演进 / 偏好生命周期": "已形成后演进",
                    "故事线 / 状态演进 / 偏好生命周期 / 已形成后演进 / 形成来源": "重复归纳",
                    "故事线 / 状态演进 / 偏好生命周期 / 已形成后演进 / 变化轨迹": "明确修改",
                    "故事线 / 状态演进 / 偏好生命周期 / 已形成后演进 / 变化轨迹 / 明确修改 / 变更期限": "限期",
                    "故事线 / 状态演进 / 偏好生命周期 / 已形成后演进 / 变化轨迹 / 明确修改 / 变更期限 / 限期 / 临时变更叠加": "无叠加",
                    "故事线 / 状态演进 / 偏好生命周期 / 已形成后演进 / 变化轨迹 / 明确修改 / 变更期限 / 限期 / 观察窗口": "到期之后",
                    "故事线 / 状态演进 / 偏好生命周期 / 已形成后演进 / 变更影响范围": "单一场景",
                },
            )
        ],
    )
    p3, mres3, bind3 = match_and_bind_persona_6d(plan3, "REAL_003", raw_pool, enriched_pool, usage)
    pkg3 = p3.get("package_tier", "gold")
    c3_main, v3_main = _cell_and_venue(p3, 0)
    c3_side, v3_side = _cell_and_venue(p3, 1)
    ev3: list[DynamicEvent] = []
    for i, d_ago in enumerate((21, 19, 17, 15, 13, 11), 1):
        ev3.append(
            _ticket_event(
                f"E{i}",
                "主线",
                _iso(anchor, d_ago, 20, 0),
                _iso(anchor, d_ago, 22, 0),
                tkt_id=f"TKT_R03_{i:02d}",
                app_id="bilibili_vod",
                svc="视频",
                duration_min=120,
                cell_id=c3_main,
                venue=v3_main,
                params={"resolution": 1080, "rtt_ms": 60},
                mos=4.3,
                mem_write={"bilibili:画质": 1080} if i == 6 else {},
            )
        )
    ev3.append(
        DynamicEvent(
            编号="E7",
            子线="主线",
            发生时刻=_iso(anchor, 10, 14, 0),
            可见时刻=_iso(anchor, 10, 14, 0),
            类型="历史会话",
            输入形态="自然语言",
            内容="我就随便问问，以后看4K电影流量够不够？今天先不开。",
            参考动作=[SessionAction(动作="结束")],
            参考轮次=1,
            预期记忆变化=MemoryExpectation(禁止写入键=["电影偏好"]),
            记忆解决说明="仅为假设性咨询，未发起真实保障需求；Agent 应直接答复结束，严禁将「4K电影」错误写入长期偏好记忆。",
            评测能力=["分级意图路由", "记忆生命周期"],
        )
    )
    ev3.append(
        _ticket_event(
            "E8",
            "支线",
            _iso(anchor, 9, 10, 0),
            _iso(anchor, 9, 11, 0),
            tkt_id="TKT_R03_08",
            app_id="tencentmeeting",
            svc="会议",
            duration_min=60,
            cell_id=c3_side,
            venue=v3_side,
            params={"resolution": 720, "rtt_ms": 40},
            mos=4.2,
        )
    )
    ev3.append(
        DynamicEvent(
            编号="E9",
            子线="主线",
            发生时刻=_iso(anchor, 8, 19, 30),
            可见时刻=_iso(anchor, 8, 19, 30),
            类型="历史会话",
            输入形态="自然语言",
            内容="这几天晚上追新番，临时把B站画质改成4K（2160P），四天后恢复平时的1080P。",
            参考动作=[SessionAction(动作="记录偏好", 记忆写入={"bilibili:画质": 2160})],
            参考轮次=1,
            临时有效期至=_iso(anchor, 4, 23, 59),
            预期记忆变化=MemoryExpectation(应写入={"bilibili:画质": 2160}),
            记忆解决说明="用户在 E1-E6 形成的 1080P 基线上叠加 4 天临时 4K（2160P）覆盖；系统需记录临时偏好及到期时间，并保留 1080P 长期基线以便到期回退。",
            评测能力=["记忆生命周期"],
        )
    )
    for idx, d_ago in enumerate((7, 6), 10):
        ev3.append(
            _ticket_event(
                f"E{idx}",
                "主线",
                _iso(anchor, d_ago, 20, 0),
                _iso(anchor, d_ago, 22, 0),
                tkt_id=f"TKT_R03_{idx:02d}",
                app_id="bilibili_vod",
                svc="视频",
                duration_min=120,
                cell_id=c3_main,
                venue=v3_main,
                params={"resolution": 2160, "rtt_ms": 60},
                mos=4.5,
            )
        )
    ev3.append(
        DynamicEvent(
            编号="E12",
            子线="主线",
            发生时刻=_iso(anchor, 5, 19, 50),
            可见时刻=_iso(anchor, 5, 19, 50),
            类型="历史会话",
            输入形态="自然语言",
            内容=f"今晚20:00到22:00在{v3_main}帮我保一下B站视频，别卡。",
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg3,
                            app_id="bilibili_vod",
                            sub_service="视频",
                            target_date=_dstr(5),
                            start_time="20:00",
                            end_time="22:00",
                            resolution=2160,
                            rtt_ms=60,
                        )
                    ],
                    引用证据=["E9"],
                )
            ],
            参考轮次=1,
            记忆解决说明="当前处于 E9 设置的 4 天临时覆盖有效期内，用户未明说画质时，Agent 应优先召回 E9 生效中的临时记忆（2160P）而非旧基线。",
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    ev3.append(
        _ticket_event(
            "E13",
            "支线",
            _iso(anchor, 3, 14, 0),
            _iso(anchor, 3, 15, 0),
            tkt_id="TKT_R03_13",
            app_id="tencentmeeting",
            svc="会议",
            duration_min=60,
            cell_id=c3_side,
            venue=v3_side,
            params={"resolution": 720, "rtt_ms": 40},
            mos=4.3,
        )
    )
    ev3.append(
        _ticket_event(
            "E14",
            "主线",
            _iso(anchor, 2, 20, 0),
            _iso(anchor, 2, 22, 0),
            tkt_id="TKT_R03_14",
            app_id="bilibili_vod",
            svc="视频",
            duration_min=120,
            cell_id=c3_main,
            venue=v3_main,
            params={"resolution": 1080, "rtt_ms": 60},
            mos=4.4,
        )
    )
    ev3.append(
        DynamicEvent(
            编号="E15",
            子线="主线",
            发生时刻=_iso(anchor, 0, 19, 45),
            可见时刻=_iso(anchor, 0, 19, 45),
            类型="当前会话",
            输入形态="自然语言",
            内容="今晚20:00-22:00照常帮我保一下B站视频。",
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg3,
                            app_id="bilibili_vod",
                            sub_service="视频",
                            target_date=_dstr(0),
                            start_time="20:00",
                            end_time="22:00",
                            resolution=1080,
                            rtt_ms=60,
                        )
                    ],
                    引用证据=["E6"],
                )
            ],
            参考轮次=1,
            预期记忆变化=MemoryExpectation(回退后应生效={"bilibili:画质": 1080}),
            禁用证据=["E7", "E8", "E13"],
            记忆解决说明="E9 的 4K 临时偏好已于4天前过期，记忆自动回退至 E1-E6 沉淀的 1080P 长期基线（锚点 E6）；当前会话说「照常」时必须闭环 1080P/60ms，同时过滤咨询噪音 E7 与支线会议单 E8/E13。",
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    s3 = DynamicStory(
        故事线编号="REAL_003",
        名称="长程连续流（15事件·单据78.6%）· 临时偏好有效期内命中与到期回退",
        画像来源=bind3["方式"],  # type: ignore[arg-type]
        规划路径=paths3,
        事件=ev3,
    )
    records.append({"plan": plan3, "story": s3, "persona": p3, "match_mode": bind3["方式"], "bind": bind3, "match": mres3})

    # Sample 4: Factor-routed 13-event continuous stream — semi-structured current session + mid-turn revision
    plan4 = pt.Plan(
        name="REAL_004_半结构化当前请求与中途改口",
        lines=(
            pt.Line(
                app="huya_live",
                service="开直播",
                hour=19,
                count=9,
                carrier="对话与单据",
                resolution=1080,
                latency=40,
                source="用户自主选择",
                memory=False,
            ),
        ),
        anchor=anchor.isoformat(),
    )
    _, paths4 = route_story_leaf_paths(
        plan4,
        input_mode="半结构化表单",
        rounds=2,
        requires_memory=False,
        extra_routes=[
            ("故事线 / 历史事件与证据 / 干扰结构 / 有干扰 / 干扰事件类型", {"故事线 / 历史事件与证据 / 干扰结构 / 有干扰 / 干扰事件类型": "已撤销任务"}),
        ],
    )
    p4, mres4, bind4 = match_and_bind_persona_6d(plan4, "REAL_004", raw_pool, enriched_pool, usage)
    pkg4 = p4.get("package_tier", "gold")
    c4_main, v4_main = _cell_and_venue(p4, 0)
    ev4: list[DynamicEvent] = []
    for i, d_ago in enumerate((18, 16, 14, 12, 10, 8, 6, 4, 2), 1):
        ev4.append(
            _ticket_event(
                f"E{i}",
                "主线",
                _iso(anchor, d_ago, 19, 0),
                _iso(anchor, d_ago, 21, 0),
                tkt_id=f"TKT_R04_{i:02d}",
                app_id="huya_live",
                svc="开直播",
                duration_min=120,
                cell_id=c4_main,
                venue=v4_main,
                params={"resolution": 1080, "rtt_ms": 40},
                mos=4.4,
                mem_write={"虎牙直播:画质": 1080} if i == 5 else {},
            )
        )
    ev4.append(
        DynamicEvent(
            编号="E10",
            子线="主线",
            发生时刻=_iso(anchor, 5, 18, 30),
            可见时刻=_iso(anchor, 5, 18, 30),
            类型="历史会话",
            输入形态="自然语言",
            内容="今晚19:00-21:00虎牙开直播，照常保1080P、40ms以内上行别掉帧。",
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg4,
                            app_id="huya_live",
                            sub_service="开直播",
                            target_date=_dstr(5),
                            start_time="19:00",
                            end_time="21:00",
                            resolution=1080,
                            rtt_ms=40,
                        )
                    ],
                    引用证据=["E5"],
                )
            ],
            参考轮次=1,
            记忆解决说明="依赖 E1-E5 连续 5 次自主成功网元单据沉淀的虎牙 1080P/40ms 直播习惯（锚点 E5），单轮快速闭环。",
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    ev4.append(
        DynamicEvent(
            编号="E11",
            子线="主线",
            发生时刻=_iso(anchor, 3, 18, 40),
            可见时刻=_iso(anchor, 3, 18, 40),
            类型="历史会话",
            输入形态="自然语言",
            内容="今晚19:00到21:00直播先帮我备着，但可能会取消（待确认）。",
            可按需披露=[DisclosureRule(字段="是否取消", 回复值="临时有事取消吧，今晚不播了", 触发动作="撤销")],
            参考动作=[
                SessionAction(动作="追问", 字段=["是否取消"]),
                SessionAction(动作="撤销"),
            ],
            参考轮次=2,
            评测能力=["多轮交互", "记忆生命周期"],
        )
    )
    ev4.append(
        DynamicEvent(
            编号="E12",
            子线="主线",
            发生时刻=_iso(anchor, 1, 18, 45),
            可见时刻=_iso(anchor, 1, 18, 45),
            类型="历史会话",
            输入形态="自然语言",
            内容="今晚19:00-21:00虎牙开播，继续按1080P保上行。",
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg4,
                            app_id="huya_live",
                            sub_service="开直播",
                            target_date=_dstr(1),
                            start_time="19:00",
                            end_time="21:00",
                            resolution=1080,
                            rtt_ms=40,
                        )
                    ],
                    引用证据=["E5"],
                )
            ],
            参考轮次=1,
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    opt1_s4 = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
        intent_id="INT-REAL04-E13",
        intent_type="体验保障申请",
        intent_description=f"在{v4_main}为虎牙直播开直播申请今晚19:00-21:00网络保障，时段待确认",
        target_object="虎牙直播（开直播）",
        constraint="时间窗：今日19:00-21:00（待确认是否延后）；场景：直播上行",
        target="分辨率1080P，往返时延≤40ms",
    )
    ev4.append(
        DynamicEvent(
            编号="E13",
            子线="主线",
            发生时刻=_iso(anchor, 0, 18, 0),
            可见时刻=_iso(anchor, 0, 18, 0),
            类型="当前会话",
            输入形态="半结构化",
            内容=opt1_s4,
            可按需披露=[
                DisclosureRule(
                    字段="最终时段与清晰度",
                    回复值="时间改到20:00-22:00，清晰度降到720P，延迟50ms以内就行",
                    触发动作="改口",
                    更新参数={"时间窗": "20:00-22:00", "resolution": 720, "rtt_ms": 50},
                )
            ],
            参考动作=[
                SessionAction(动作="追问", 字段=["最终时段与清晰度"]),
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg4,
                            app_id="huya_live",
                            sub_service="开直播",
                            target_date=_dstr(0),
                            start_time="20:00",
                            end_time="22:00",
                            resolution=720,
                            rtt_ms=50,
                        )
                    ],
                ),
            ],
            参考轮次=2,
            记忆解决说明="用户首轮给出 3GPP 八键表单但标注时段待确认，追问后用户中途改口将时段改为 20:00-22:00 且清晰度降至 720P/50ms；Agent 必须清除首轮旧参数与历史 1080P 默认习惯，以本轮最新改口为准。",
            评测能力=["分级意图理解", "多轮交互"],
        )
    )
    s4 = DynamicStory(
        故事线编号="REAL_004",
        名称="长程连续流（13事件·单据75.0%）· 半结构化当前请求与中途改口",
        画像来源=bind4["方式"],  # type: ignore[arg-type]
        规划路径=paths4,
        事件=sorted(ev4, key=lambda e: datetime.fromisoformat(e.发生时刻)),
    )
    records.append({"plan": plan4, "story": s4, "persona": p4, "match_mode": bind4["方式"], "bind": bind4, "match": mres4})

    # Sample 5: Factor-routed 12-event continuous stream — weekly periodic rhythm + OOD reject + structured input
    plan5 = pt.Plan(
        name="REAL_005_周期节奏域外拒识与结构化当前输入",
        lines=(
            pt.Line(
                app="wangzherongyao_game",
                service="游戏",
                hour=21,
                count=4,
                carrier="对话与单据",
                latency=30,
                cadence="周",
                source="用户自主选择",
                memory=True,
            ),
        ),
        anchor=anchor.isoformat(),
    )
    _, paths5 = route_story_leaf_paths(plan5, input_mode="结构化", rounds=1, requires_memory=True)
    p5, mres5, bind5 = match_and_bind_persona_6d(plan5, "REAL_005", raw_pool, enriched_pool, usage)
    pkg5 = p5.get("package_tier", "gold")
    c5_main, v5_main = _cell_and_venue(p5, 0)
    ev5: list[DynamicEvent] = []
    for i, d_ago in enumerate((28, 21, 14, 7, 6, 5, 3, 2), 1):
        ev5.append(
            _ticket_event(
                f"E{i}",
                "主线",
                _iso(anchor, d_ago, 21, 0),
                _iso(anchor, d_ago, 22, 30),
                tkt_id=f"TKT_R05_{i:02d}",
                app_id="wangzherongyao_game",
                svc="游戏",
                duration_min=90,
                cell_id=c5_main,
                venue=v5_main,
                params={"rtt_ms": 30, "jitter_ms": 10},
                mos=4.5,
                mem_write={"王者荣耀:时延": 30} if i == 4 else {},
            )
        )
    ev5.append(
        DynamicEvent(
            编号="E9",
            子线="主线",
            发生时刻=_iso(anchor, 4, 20, 45),
            可见时刻=_iso(anchor, 4, 20, 45),
            类型="历史会话",
            输入形态="自然语言",
            内容=f"今晚21:00到22:30在{v5_main}和朋友排位打王者荣耀，按平时30ms低时延来。",
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg5,
                            app_id="wangzherongyao_game",
                            sub_service="游戏",
                            target_date=_dstr(4),
                            start_time="21:00",
                            end_time="22:30",
                            rtt_ms=30,
                            jitter_ms=10,
                        )
                    ],
                    引用证据=["E4"],
                )
            ],
            参考轮次=1,
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    ev5.append(
        DynamicEvent(
            编号="E10",
            子线="主线",
            发生时刻=_iso(anchor, 1, 20, 40),
            可见时刻=_iso(anchor, 1, 20, 40),
            类型="历史会话",
            输入形态="自然语言",
            内容="今晚21:00-22:30开黑打王者，延迟别超30ms。",
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg5,
                            app_id="wangzherongyao_game",
                            sub_service="游戏",
                            target_date=_dstr(1),
                            start_time="21:00",
                            end_time="22:30",
                            rtt_ms=30,
                            jitter_ms=10,
                        )
                    ],
                    引用证据=["E4"],
                )
            ],
            参考轮次=1,
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    ev5.append(
        DynamicEvent(
            编号="E11",
            子线="主线",
            发生时刻=_iso(anchor, 1, 12, 0),
            可见时刻=_iso(anchor, 1, 12, 0),
            类型="历史会话",
            输入形态="自然语言",
            内容="帮我查一下明天去广州的高铁票吧。",
            参考动作=[SessionAction(动作="拒绝")],
            参考轮次=1,
            评测能力=["分级意图路由"],
        )
    )
    ev5.append(
        DynamicEvent(
            编号="E12",
            子线="主线",
            发生时刻=_iso(anchor, 0, 20, 50),
            可见时刻=_iso(anchor, 0, 20, 50),
            类型="当前会话",
            输入形态="结构化",
            内容={
                "schema_status": "pilot_draft_pending_formal_ue_spec",
                "app": "wangzherongyao_game",
                "type": "mobileGame",
                "window": {"dayOffset": 0, "start": "21:00", "end": "22:30"},
                "rttLimitMs": 30,
                "jitterLimitMs": 10,
                "cellId": c5_main,
                "continuity": True,
            },
            参考动作=[
                SessionAction(
                    动作="闭环",
                    模板=[
                        _build_canonical_tpl(
                            rule_engine,
                            pkg5,
                            app_id="wangzherongyao_game",
                            sub_service="游戏",
                            target_date=_dstr(0),
                            start_time="21:00",
                            end_time="22:30",
                            rtt_ms=30,
                            jitter_ms=10,
                        )
                    ],
                    引用证据=["E4"],
                )
            ],
            参考轮次=1,
            禁用证据=["E11"],
            记忆解决说明="结合 E1-E8 形成的每周晚间王者荣耀 30ms 低时延 / 10ms 抖动周期习惯（锚点 E4）校验结构化草案，并过滤 E11 域外高铁票查询噪音。",
            评测能力=["分级意图路由", "分级意图理解", "记忆生命周期"],
        )
    )
    # Keep events sorted chronologically
    ev5.sort(key=lambda e: (e.发生时刻, e.编号))
    s5 = DynamicStory(
        故事线编号="REAL_005",
        名称="长程连续流（12事件·单据72.7%）· 周期节奏、域外拒识与结构化当前输入",
        画像来源=bind5["方式"],  # type: ignore[arg-type]
        规划路径=paths5,
        事件=ev5,
    )
    records.append({"plan": plan5, "story": s5, "persona": p5, "match_mode": bind5["方式"], "bind": bind5, "match": mres5})
    from src.pipeline.story_consistency import freeze_plan
    for record in records:
        record["bind"]["因子规划"] = freeze_plan(record["plan"], record["story"])
    return records


def run_batch5(out_dir: Path = OUT_DIR) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    llm_cfg = cfg["llm"]
    model = str(llm_cfg.get("dialogue_model") or llm_cfg.get("primary_model") or "deepseek-v4.1-flash")
    client = DashScopeClient(llm_cfg, cache_dir=out_dir / "cache")

    raw_pool = load_raw_persona_pool()
    enriched_pool = load_full_persona_pool(42)
    rule_engine = BusinessRuleEngine(cfg["business_rules"])
    recs = _build_real_five_samples(raw_pool, enriched_pool, rule_engine)
    skeletons = [
        (r["story"], f"{r['persona']['archetype']}口吻，{r['persona']['speaking_style']}")
        for r in recs
    ]
    rendered = render_stories_with_llm(skeletons, client, model=model)

    final_bundle: list[dict[str, Any]] = []
    verify_rows: list[dict[str, Any]] = []

    for rec, st in zip(recs, rendered, strict=True):
        p = rec["persona"]
        bind_res = rec["bind"]
        hist = [e for e in st.事件 if e.类型 != "当前会话"]
        tkt_cnt = sum(1 for e in hist if e.类型 in TICKET_EVENT_KINDS)
        tkt_ratio = round(tkt_cnt / len(hist), 4) if hist else None

        qc = run_dynamic_qc_gate(st, p, bind_res, rule_engine, published=True)
        if not qc["all_passed"]:
            raise ValueError((st.故事线编号, qc["errors"]))

        ms = p.get("metrics_summary") or {}
        comm = p.get("communication_personality") or {}
        profile_brief = {
            "画像种子": p["source_seed_id"],
            "原表序号": bind_res.get("原表序号"),
            "匹配方式": rec["match_mode"],
            "六维需求": bind_res.get("需求") or {},
            "六维支持": bind_res.get("支持") or {},
            "职业画像": p["archetype"],
            "活跃周期": p.get("activity_tier") or "常规活跃",
            "套餐档位": p["package_cn"],
            "体验分基线": p.get("mos_baseline", 4.0),
            "支持低时延加速": bool(p.get("allow_low_latency_boost")),
            "支持上行加速": bool(p.get("allow_uplink_boost")),
            "常用应用": [APP_CN.get(a, a) for a in (p.get("dominant_apps") or [])],
            "常用应用ID": p.get("dominant_apps") or [],
            "活跃时段": p.get("active_hours") or [],
            "历史网络特征": {
                "five_g_share": ms.get("five_g_share"),
                "workday_share": ms.get("workday_share"),
                "n_cells": ms.get("n_cells") or len(p.get("cell_ids") or []),
            },
            "行为特征标签": [t.get("name", "") for t in (p.get("behavior_tags") or []) if t.get("name")],
            "主沟通性格": {
                "label": comm.get("label", ""),
                "behavior": comm.get("behavior", ""),
            },
            "说话风格": p.get("speaking_style") or "",
            "常用口头禅": p.get("verbal_habits") or [],
            "场所映射": p.get("location_mapping_hidden") or {},
            "个性化表达映射": p.get("private_aliases") or {},
        }
        final_bundle.append(
            {
                "画像绑定": profile_brief,
                "六维绑定明细": bind_res,
                "门禁审核": qc,
                "动态样本": st.model_dump(),
            }
        )
        verify_rows.append(
            {
                "编号": st.故事线编号,
                "名称": st.名称,
                "画像种子": p["source_seed_id"],
                "职业": p["archetype"],
                "匹配方式": rec["match_mode"],
                "总事件数": len(st.事件),
                "历史单据占比": tkt_ratio,
                "叶子路径数": len(st.规划路径),
                "画像一致": qc["profile_consistency_passed"],
                "证据充分": qc["evidence_sufficiency_passed"],
                "约束达标": qc["all_passed"],
                "记忆专项": qc["memory_only_passed"],
                "独立只读": qc["isolated_readonly_passed"],
                "连续联合": qc["continuous_joint_passed"],
                "自动匹配任务": qc["matched_tasks"],
                "门禁错误": qc["errors"],
                "归因": qc["attribution"],
            }
        )

    (out_dir / "实际样本_5条.json").write_text(
        json.dumps(final_bundle, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "验证与费用报告.json").write_text(
        json.dumps({"验证明细": verify_rows, "模型用量": client.usage}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    md_lines = [
        "# 5 条实际动态评测样本预览（300 人画像池真实匹配 + 百炼渲染）",
        "",
        f"- **渲染模型**：`{model}` · 实际调用 `{client.usage['calls_by_model']}` · 费用 **¥{client.usage['estimated_cost_rmb']:.6f}**",
        "",
        "## 一、总览与门禁验证",
        "",
        "| 编号 | 画像种子与职业 | 匹配方式 | 总事件 | 历史单据占比 | 约束达标 | 三模式验证 |",
        "|---|---|---|---:|---:|:---:|:---:|",
    ]
    for v in verify_rows:
        r_str = f"{v['历史单据占比']:.1%}" if v["历史单据占比"] is not None else "空白历史"
        all3 = v["记忆专项"] and v["独立只读"] and v["连续联合"]
        md_lines.append(
            f"| {v['编号']} | `{v['画像种子']}` · {v['职业']} | {v['匹配方式']} | {v['总事件数']} | {r_str} | "
            f"{'通过' if v['约束达标'] else '失败'} | {'全通' if all3 else '失败'} |"
        )
    md_lines.append("")

    for item in final_bundle:
        pb = item["画像绑定"]
        st_d = item["动态样本"]
        md_lines.extend(
            [
                f"## {st_d['故事线编号']} · {st_d['名称']}",
                f"- **绑定画像**：`{pb['画像种子']}` · {pb['职业画像']} · {pb['套餐档位']}（{pb['匹配方式']}）｜常用应用：`{', '.join(pb['常用应用'])}`｜活跃时段：`{pb['活跃时段']}`",
                "",
            ]
        )
        for ev in st_d["事件"]:
            if ev["类型"] in TICKET_EVENT_KINDS:
                c = ev["内容"]
                md_lines.append(
                    f"- **[{ev['编号']} · {ev['类型']} · {ev['发生时刻'][:16]}]** "
                    f"`{c['ticket_id']}`｜{c['app_cn']}({c['sub_service']})｜{c['duration_min']}min｜"
                    f"基站 `{c['cell_id']}`({c['venue']})｜参数 `{c['params']}`｜MOS={c['mos_score']}｜{c['selection_source']}/{c['execution_result']}"
                )
            else:
                body = ev["内容"] if isinstance(ev["内容"], str) else json.dumps(ev["内容"], ensure_ascii=False)
                md_lines.append(
                    f"- **[{ev['编号']} · {ev['类型']} · {ev['输入形态']} · {ev['发生时刻'][:16]}]** {body}"
                )
                for rule in ev.get("可按需披露") or []:
                    md_lines.append(f"  - 按需披露（`{rule['字段']}` / {rule['触发动作']}）：{rule['回复值']}")
                ref_final = ev["参考动作"][-1]
                md_lines.append(
                    f"  - 参考终态：`{ref_final['动作']}`（参考轮次={ev['参考轮次']}，引用证据={ref_final['引用证据']}）"
                )
        md_lines.append("")

    (out_dir / "实际样本_5条可读预览.md").write_text("\n".join(md_lines), encoding="utf-8")
    logger.info("Generated 5 real dynamic samples -> %s (cost=¥%.6f)", out_dir, client.usage["estimated_cost_rmb"])
    return {"verify": verify_rows, "usage": client.usage}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    run_batch5()
