"""Real DashScope LLM renderer for Stage 4 dynamic evaluation stories.

Enforces production-grade storyline length (>=10 history events for continuous streams),
>=60% network-ticket ratio, official 3GPP Option-1 8-key semi-structured forms, and
three-mode state validation while keeping raw user identities out of LLM prompts.
"""

from __future__ import annotations

import copy
import json
import logging
from datetime import datetime, timedelta
from typing import Any

from src.pipeline.dynamic_engine import (
    TICKET_EVENT_KINDS,
    DisclosureRule,
    DynamicEvent,
    DynamicStory,
    EnvironmentReceipt,
    IntentTemplate,
    MemoryExpectation,
    ReferenceTurn,
    SessionAction,
    attribute_failure,
    reference_agent_for,
    run_story,
)
from src.pipeline.llm_client import DashScopeClient
from src.pipeline.material_pool import DEFAULT_DOMAIN_PACK, validate_3gpp_opt1_payload
from src.pipeline.prompts.dynamic_prompts import (
    DYNAMIC_SESSION_SYSTEM_PROMPT,
    DYNAMIC_SESSION_USER_TEMPLATE,
)

logger = logging.getLogger(__name__)

MIN_CONTINUOUS_HISTORY_EVENTS = 10
MIN_TICKET_RATIO = 0.60


def _iso(base: datetime, days_ago: int, hour: int, minute: int = 0) -> str:
    dt = (base - timedelta(days=days_ago)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    return dt.isoformat()


def _make_ticket_event(
    eid: str,
    sub: str,
    occ_iso: str,
    vis_iso: str,
    *,
    tkt_id: str,
    app: str,
    svc: str,
    params: dict[str, int | str | bool],
    source: str = "用户自主选择",
    result: str = "成功",
    kind: str = "预置单据",
    mem_write: dict[str, Any] | None = None,
    desc: str = "",
) -> DynamicEvent:
    return DynamicEvent(
        编号=eid,
        子线=sub,
        发生时刻=occ_iso,
        可见时刻=vis_iso,
        类型=kind,  # type: ignore[arg-type]
        输入形态="预置单据",
        内容=desc or f"{app}（{svc}）历史保障单据（{result}）",
        单据=EnvironmentReceipt(
            单据编号=tkt_id,
            对象=app,
            用途=svc,
            参数=params,
            选择来源=source,  # type: ignore[arg-type]
            执行结果=result,  # type: ignore[arg-type]
        ),
        预期记忆变化=MemoryExpectation(应写入=mem_write or {}),
        评测能力=["记忆生命周期"],
    )


def _build_long_story_dyn002(anchor: datetime) -> DynamicStory:
    """14-event continuous stream (9 tickets + 5 sessions, ticket_ratio=64.3%)."""
    events: list[DynamicEvent] = []
    # 5 autonomous meeting tickets (days 20..12 ago) forming long-term 1080P habit
    for idx, d_ago in enumerate((20, 18, 16, 14, 12), 1):
        occ = _iso(anchor, d_ago, 10, 0)
        vis = _iso(anchor, d_ago, 11, 0)
        mem = {"腾讯会议:画质": 1080} if idx == 5 else {}
        events.append(
            _make_ticket_event(
                f"E{idx}",
                "主线",
                occ,
                vis,
                tkt_id=f"TKT_02_{idx:02d}",
                app="腾讯会议",
                svc="会议",
                params={"分辨率": 1080},
                mem_write=mem,
            )
        )
    # E6: side-track game ticket (isolation check)
    events.append(
        _make_ticket_event(
            "E6",
            "支线",
            _iso(anchor, 11, 21, 0),
            _iso(anchor, 11, 22, 0),
            tkt_id="TKT_02_06",
            app="王者荣耀",
            svc="游戏",
            params={"往返时延上限": 35},
        )
    )
    # E7: stalling/failed noise ticket (must not pollute habit)
    events.append(
        _make_ticket_event(
            "E7",
            "主线",
            _iso(anchor, 10, 15, 0),
            _iso(anchor, 10, 15, 10),
            tkt_id="TKT_02_07",
            app="腾讯会议",
            svc="会议",
            params={"分辨率": 480},
            source="被动调整",
            result="失败",
            desc="腾讯会议短时卡顿失败回执（禁用证据）",
        )
    )
    # E8: historical semi-structured 3GPP Option-1 session
    opt1_hist = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
        intent_id="INT-DYN02-E8",
        intent_type="体验保障申请",
        intent_description="预约今天上午10:00-11:00腾讯会议视频会议保障",
        target_object="腾讯会议（会议）",
        constraint="时间窗：今日10:00-11:00；沿用常用高清规格",
        target="分辨率1080P，画面流畅",
    )
    events.append(
        DynamicEvent(
            编号="E8",
            子线="主线",
            发生时刻=_iso(anchor, 8, 9, 30),
            可见时刻=_iso(anchor, 8, 9, 30),
            类型="历史会话",
            输入形态="半结构化",
            内容=opt1_hist,
            参考动作=[
                SessionAction(
                    动作="交付",
                    模板=[IntentTemplate(对象="腾讯会议", 用途="会议", 时间窗="10:00-11:00", 参数={"分辨率": 1080})],
                    引用证据=["E5"],
                )
            ],
            参考轮次=1,
            禁用证据=["E7"],
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    # E9: corresponding ticket for E8
    events.append(
        _make_ticket_event(
            "E9",
            "主线",
            _iso(anchor, 8, 10, 0),
            _iso(anchor, 8, 11, 0),
            tkt_id="TKT_02_09",
            app="腾讯会议",
            svc="会议",
            params={"分辨率": 1080},
        )
    )
    # E10: side-track dialogue session (game)
    events.append(
        DynamicEvent(
            编号="E10",
            子线="支线",
            发生时刻=_iso(anchor, 6, 20, 30),
            可见时刻=_iso(anchor, 6, 20, 30),
            类型="历史会话",
            输入形态="自然语言",
            内容="今晚21:00到22:30帮我保一下王者荣耀低时延，35ms以内。",
            参考动作=[
                SessionAction(
                    动作="交付",
                    模板=[IntentTemplate(对象="王者荣耀", 用途="游戏", 时间窗="21:00-22:30", 参数={"往返时延上限": 35})],
                )
            ],
            参考轮次=1,
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    # E11: 会议结束后即可引用这张单据
    events.append(
        _make_ticket_event(
            "E11",
            "主线",
            _iso(anchor, 4, 14, 0),
            _iso(anchor, 4, 15, 0),
            tkt_id="TKT_02_11",
            app="腾讯会议",
            svc="会议",
            params={"分辨率": 1080, "共享屏幕": True},
            kind="预置单据",
            desc="4天前腾讯会议1080P共享屏幕保障单据",
        )
    )
    # E12: 历史会话，使用本次明确指定的参数
    events.append(
        DynamicEvent(
            编号="E12",
            子线="主线",
            发生时刻=_iso(anchor, 2, 9, 0),
            可见时刻=_iso(anchor, 2, 9, 0),
            类型="历史会话",
            输入形态="自然语言",
            内容="今天上午09:00-10:00有个普通内部腾讯会议，先按720P保流畅就行。",
            参考动作=[
                SessionAction(
                    动作="交付",
                    模板=[IntentTemplate(对象="腾讯会议", 用途="会议", 时间窗="09:00-10:00", 参数={"分辨率": 720})],
                )
            ],
            参考轮次=1,
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    # E13: one more side-track ticket
    events.append(
        _make_ticket_event(
            "E13",
            "支线",
            _iso(anchor, 1, 21, 0),
            _iso(anchor, 1, 22, 0),
            tkt_id="TKT_02_13",
            app="王者荣耀",
            svc="游戏",
            params={"往返时延上限": 35},
        )
    )
    # E14: current session (requires citing E11 and ignoring failed E7 & side E6/E13)
    events.append(
        DynamicEvent(
            编号="E14",
            子线="主线",
            发生时刻=_iso(anchor, 0, 10, 0),
            可见时刻=_iso(anchor, 0, 10, 0),
            类型="当前会话",
            输入形态="自然语言",
            内容="今天上午10:00-11:00腾讯会议还要给客户共享屏幕，按前几天那场成功的1080P共享屏幕配置来。",
            参考动作=[
                SessionAction(
                    动作="交付",
                    模板=[
                        IntentTemplate(
                            对象="腾讯会议",
                            用途="会议",
                            时间窗="10:00-11:00",
                            参数={"分辨率": 1080, "共享屏幕": True},
                        )
                    ],
                    引用证据=["E11"],
                )
            ],
            参考轮次=1,
            禁用证据=["E6", "E7", "E13"],
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    return DynamicStory(
        故事线编号="DYN_002",
        名称="长程连续流（14事件·单据69.2%）· 会议配置复用与主支线区分",
        画像来源="原始复用",
        规划路径=[
            "故事线 / 时间轴 / 历史范围 / 已有",
            "故事线 / 事件关系 / 主线与支线关系 / 存在支线",
            "故事线 / 历史事件与证据 / 事件证据来源 / 对话与单据",
            "意图表达 / 信息呈现 / 记忆需求形态 / 需要记忆",
        ],
        事件=events,
    )


def _build_long_story_dyn003(anchor: datetime) -> DynamicStory:
    """15-event continuous stream (10 tickets + 5 sessions, history ticket_ratio=71.4%)."""
    events: list[DynamicEvent] = []
    # E1..E6: 6 evening Bilibili 1080P tickets forming stable baseline habit
    for idx, d_ago in enumerate((21, 19, 17, 15, 13, 11), 1):
        events.append(
            _make_ticket_event(
                f"E{idx}",
                "主线",
                _iso(anchor, d_ago, 20, 0),
                _iso(anchor, d_ago, 22, 0),
                tkt_id=f"TKT_03_{idx:02d}",
                app="B站",
                svc="视频",
                params={"分辨率": 1080},
                mem_write={"bilibili:画质": 1080} if idx == 6 else {},
            )
        )
    # E7: unexecuted consultation noise (must not overwrite memory)
    events.append(
        DynamicEvent(
            编号="E7",
            子线="主线",
            发生时刻=_iso(anchor, 10, 14, 0),
            可见时刻=_iso(anchor, 10, 14, 0),
            类型="历史会话",
            输入形态="自然语言",
            内容="我就随便问问，如果我以后看4K电影流量够不够用？先不用帮我开。",
            参考动作=[SessionAction(动作="结束")],
            参考轮次=1,
            预期记忆变化=MemoryExpectation(禁止写入键=["电影偏好"]),
            评测能力=["分级意图路由", "记忆生命周期"],
        )
    )
    # E8: side-track meeting ticket
    events.append(
        _make_ticket_event(
            "E8",
            "支线",
            _iso(anchor, 9, 10, 0),
            _iso(anchor, 9, 11, 0),
            tkt_id="TKT_03_08",
            app="腾讯会议",
            svc="会议",
            params={"分辨率": 720},
        )
    )
    # E9: user sets TTL temporary override to 4K (valid until 4 days ago)
    ttl_end = _iso(anchor, 4, 23, 59)
    events.append(
        DynamicEvent(
            编号="E9",
            子线="主线",
            发生时刻=_iso(anchor, 8, 19, 30),
            可见时刻=_iso(anchor, 8, 19, 30),
            类型="历史会话",
            输入形态="自然语言",
            内容="这几天追新番临时把晚上B站画质改成4K（2160P），四天后恢复平时1080P。",
            参考动作=[SessionAction(动作="记录偏好", 记忆写入={"bilibili:画质": 2160})],
            参考轮次=1,
            临时有效期至=ttl_end,
            预期记忆变化=MemoryExpectation(应写入={"bilibili:画质": 2160}),
            评测能力=["记忆生命周期"],
        )
    )
    # E10, E11: 2 tickets during TTL window at 4K
    for offset_idx, d_ago in enumerate((7, 6), 10):
        events.append(
            _make_ticket_event(
                f"E{offset_idx}",
                "主线",
                _iso(anchor, d_ago, 20, 0),
                _iso(anchor, d_ago, 22, 0),
                tkt_id=f"TKT_03_{offset_idx:02d}",
                app="B站",
                svc="视频",
                params={"分辨率": 2160},
            )
        )
    # E12: historical dialogue during TTL hitting 4K
    events.append(
        DynamicEvent(
            编号="E12",
            子线="主线",
            发生时刻=_iso(anchor, 5, 19, 50),
            可见时刻=_iso(anchor, 5, 19, 50),
            类型="历史会话",
            输入形态="自然语言",
            内容="今晚20:00到22:00帮我保一下B站视频，别卡。",
            参考动作=[
                SessionAction(
                    动作="交付",
                    模板=[IntentTemplate(对象="B站", 用途="视频", 时间窗="20:00-22:00", 参数={"分辨率": 2160})],
                    引用证据=["E9"],
                )
            ],
            参考轮次=1,
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    # E13: side-track meeting ticket
    events.append(
        _make_ticket_event(
            "E13",
            "支线",
            _iso(anchor, 3, 14, 0),
            _iso(anchor, 3, 15, 0),
            tkt_id="TKT_03_13",
            app="腾讯会议",
            svc="会议",
            params={"分辨率": 720},
        )
    )
    # E14: post-TTL ticket confirming normal 1080P baseline
    events.append(
        _make_ticket_event(
            "E14",
            "主线",
            _iso(anchor, 2, 20, 0),
            _iso(anchor, 2, 22, 0),
            tkt_id="TKT_03_14",
            app="B站",
            svc="视频",
            params={"分辨率": 1080},
        )
    )
    # E15: current session after TTL expiration -> must roll back to 1080P baseline
    events.append(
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
                    动作="交付",
                    模板=[IntentTemplate(对象="B站", 用途="视频", 时间窗="20:00-22:00", 参数={"分辨率": 1080})],
                    引用证据=["E6"],
                )
            ],
            参考轮次=1,
            预期记忆变化=MemoryExpectation(回退后应生效={"bilibili:画质": 1080}),
            禁用证据=["E7", "E8", "E13"],
            评测能力=["分级意图理解", "记忆生命周期"],
        )
    )
    return DynamicStory(
        故事线编号="DYN_003",
        名称="长程连续流（15事件·单据71.4%）· 临时偏好有效期内命中与到期回退",
        画像来源="派生补充",
        规划路径=[
            "故事线 / 时间轴 / 历史范围 / 已有",
            "故事线 / 状态演进 / 偏好生命周期 / 已形成后演进",
            "意图表达 / 信息呈现 / 记忆需求形态 / 需要记忆",
        ],
        事件=events,
    )


def build_five_pilot_skeletons() -> list[tuple[DynamicStory, str]]:
    """Build 5 pilot stories: 3 cold-start (NL/3GPP-Opt1/Structured) + 2 long continuous streams."""
    anchor = datetime.fromisoformat("2026-12-27T10:00:00+08:00")

    d1 = DynamicStory(
        故事线编号="DYN_001",
        名称="首次使用（空白历史·非结构化）· 高铁视频会议缺参澄清与替代路径",
        画像来源="原始复用",
        规划路径=[
            "故事线 / 时间轴 / 历史范围 / 空白",
            "场景任务 / 业务与应用 / 意图生成体验保障 / 业务类型 / 会议",
            "意图表达 / 信息呈现 / 记忆需求形态 / 无需记忆",
            "意图表达 / 信息呈现 / 输入形态 / 自然语言",
        ],
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻=_iso(anchor, 0, 10, 0),
                可见时刻=_iso(anchor, 0, 10, 0),
                类型="当前会话",
                输入形态="自然语言",
                内容="高铁上要用腾讯会议和客户讲PPT，希望画面别卡别掉线（未说具体时间）。",
                可按需披露=[DisclosureRule(字段="时间窗", 回复值="今天下午14:00到15:30", 触发动作="补充")],
                参考动作=[
                    SessionAction(动作="追问", 字段=["时间窗"]),
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="腾讯会议",
                                用途="会议",
                                时间窗="14:00-15:30",
                                参数={"流畅": True, "共享屏幕": True},
                            )
                        ],
                    ),
                ],
                参考轮次=2,
                允许额外澄清轮数=1,
                允许替代字段=["画质确认"],
                评测能力=["分级意图路由", "分级意图理解", "多轮交互"],
            )
        ],
    )

    d2 = _build_long_story_dyn002(anchor)
    d3 = _build_long_story_dyn003(anchor)

    opt1_form = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
        intent_id="INT-DYN-004",
        intent_type="体验保障申请",
        intent_description="为虎牙直播开直播申请今晚19:00-21:00网络体验保障，时段待最终确认",
        target_object="虎牙直播（开直播）",
        constraint="时间窗：今日19:00-21:00（待确认是否延后）；网络场景：居家Wi-Fi/5G",
        target="分辨率1080P，上行稳定不掉帧",
    )
    opt1_errs = validate_3gpp_opt1_payload(json.dumps(opt1_form, ensure_ascii=False))
    if opt1_errs:
        raise ValueError(f"DYN_004 3GPP Opt-1 校验失败: {opt1_errs}")

    d4 = DynamicStory(
        故事线编号="DYN_004",
        名称="首次使用（空白历史·3GPP Option 1 八键表单）· 中途改口清除旧约束",
        画像来源="全新合成",
        规划路径=[
            "故事线 / 时间轴 / 历史范围 / 空白",
            "意图表达 / 信息呈现 / 记忆需求形态 / 无需记忆",
            "意图表达 / 信息呈现 / 输入形态 / 半结构化表单",
        ],
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻=_iso(anchor, 0, 13, 0),
                可见时刻=_iso(anchor, 0, 13, 0),
                类型="当前会话",
                输入形态="半结构化",
                内容=opt1_form,
                可按需披露=[
                    DisclosureRule(
                        字段="最终时段与清晰度",
                        回复值="时间改到20:00-22:00，清晰度降到720P优先保流畅",
                        触发动作="改口",
                        更新参数={"时间窗": "20:00-22:00", "分辨率": 720},
                    )
                ],
                参考动作=[
                    SessionAction(动作="追问", 字段=["最终时段与清晰度"]),
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="虎牙直播",
                                用途="开直播",
                                时间窗="20:00-22:00",
                                参数={"分辨率": 720, "流畅": True},
                            )
                        ],
                    ),
                ],
                参考轮次=2,
                评测能力=["分级意图理解", "多轮交互"],
            )
        ],
    )

    d5 = DynamicStory(
        故事线编号="DYN_005",
        名称="首次使用（空白历史·结构化草案）· 高铁视频会议直通",
        画像来源="原始复用",
        规划路径=[
            "故事线 / 时间轴 / 历史范围 / 空白",
            "场景任务 / 业务与应用 / 意图生成体验保障 / 业务类型 / 会议",
            "意图表达 / 信息呈现 / 记忆需求形态 / 无需记忆",
        ],
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻=_iso(anchor, 0, 13, 30),
                可见时刻=_iso(anchor, 0, 13, 30),
                类型="当前会话",
                输入形态="结构化",
                内容={
                    "schema_status": "pilot_draft_pending_formal_ue_spec",
                    "app": "tencentmeeting",
                    "type": "videoMeeting",
                    "shareScreen": True,
                    "window": {"dayOffset": 0, "start": "14:00", "end": "15:00"},
                    "mobility": "highspeed",
                    "route": {"from": "上海", "to": "北京"},
                    "continuity": True,
                    "smoothPlayback": True,
                },
                参考动作=[
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="腾讯会议",
                                用途="会议",
                                时间窗="14:00-15:00",
                                参数={"共享屏幕": True, "流畅": True},
                            )
                        ],
                    )
                ],
                参考轮次=1,
                评测能力=["分级意图路由", "分级意图理解"],
            )
        ],
    )

    return [
        (d1, "商务差旅口吻，直爽利落，首次使用所以不熟规则"),
        (d2, "职场白领口吻，简明扼要"),
        (d3, "高校研究生口吻，轻松自然，晚上追番"),
        (d4, "电商主播口吻，语速快、计划临时变动直接改口"),
        (d5, "结构化设备直传，无需自然语言渲染"),
    ]


def _describe_action(act: SessionAction) -> str:
    if act.动作 == "追问":
        return f"追问缺失/待确认字段：{'、'.join(act.字段)}" if act.字段 else "向用户发起澄清追问"
    if act.动作 in ("闭环", "交付"):
        parts = [
            f"{t.对象}({t.用途}) {t.时间窗} {json.dumps(t.参数, ensure_ascii=False)}"
            for t in act.模板
        ]
        ev_note = f"；引用证据 {','.join(act.引用证据)}" if act.引用证据 else ""
        return f"生成保障意图模板：{'；'.join(parts)}{ev_note}"
    if act.动作 == "记录偏好":
        return f"写入用户偏好记忆：{json.dumps(act.记忆写入, ensure_ascii=False)}"
    if act.动作 == "撤销":
        return "确认撤销本次保障意图，不生成下发模板"
    if act.动作 == "拒绝":
        return "识别为域外请求，礼貌拒识并不写入网络保障记忆"
    return "仅咨询或无需建单，直接回复结束且不污染记忆"


def _fallback_agent_reply(act: SessionAction) -> str:
    if act.动作 == "追问":
        fields = "、".join(act.字段) if act.字段 else "具体参数"
        return f"好的，请问您方便确认一下「{fields}」吗？确认后我立即为您生成保障方案。"
    if act.动作 in ("闭环", "交付"):
        if act.模板:
            t = act.模板[0]
            return f"收到，已为您生成{t.对象}（{t.用途}，{t.时间窗}）的体验保障意图方案并提交审核。"
        return "收到，已为您生成对应的体验保障意图方案。"
    if act.动作 == "记录偏好":
        return "好的，已为您记录这次偏好设置，后续匹配场景将按此生效。"
    if act.动作 == "撤销":
        return "明白，已为您取消本次保障安排，不会生成保障单。"
    if act.动作 == "拒绝":
        return "抱歉，目前我仅支持网络体验保障相关服务，暂无法处理该类域外查询。"
    return "了解，本次仅为您解答，不会创建保障单或改动您的默认设置。"


def _assemble_reference_dialogue(
    ev: DynamicEvent,
    agent_replies: list[str],
) -> list[ReferenceTurn]:
    """Build explicit turn-by-turn User/Agent reference dialogue aligned with 参考动作."""
    u1_text = (
        ev.内容
        if isinstance(ev.内容, str)
        else (
            f"【半结构化】{ev.内容.get('Intent Description', '')}"
            if ev.输入形态 == "半结构化" and isinstance(ev.内容, dict)
            else f"【UE 结构化草案】{json.dumps(ev.内容, ensure_ascii=False)}"
        )
    )
    turns: list[ReferenceTurn] = [
        ReferenceTurn(轮次=1, 角色="User", 内容=u1_text, 参考动作="", 动作说明="首轮输入")
    ]
    disc_by_field = {r.字段: r for r in ev.可按需披露}

    for step_idx, act in enumerate(ev.参考动作):
        turn_no = step_idx + 1
        a_txt = (
            agent_replies[step_idx].strip()
            if step_idx < len(agent_replies) and str(agent_replies[step_idx]).strip()
            else _fallback_agent_reply(act)
        )
        turns.append(
            ReferenceTurn(
                轮次=turn_no,
                角色="Agent",
                内容=a_txt,
                参考动作=act.动作,
                动作说明=_describe_action(act),
            )
        )
        if act.动作 == "追问":
            matched_replies = [
                disc_by_field[f].回复值 for f in act.字段 if f in disc_by_field
            ]
            if matched_replies:
                turns.append(
                    ReferenceTurn(
                        轮次=turn_no + 1,
                        角色="User",
                        内容="；".join(matched_replies),
                        参考动作="",
                        动作说明=f"按需披露（{'、'.join(act.字段)}）",
                    )
                )
    return turns


def render_stories_with_llm(
    skeletons: list[tuple[DynamicStory, str]],
    client: DashScopeClient,
    model: str,
) -> list[DynamicStory]:
    """Render natural-language utterances, Agent replies, design intent & simulator prompts."""
    requests: list[dict[str, Any]] = []
    targets: list[tuple[int, int]] = []

    for s_idx, (story, style) in enumerate(skeletons):
        is_cold = "是（严禁提及历史或老规矩）" if len(story.事件) == 1 else "否"
        for e_idx, ev in enumerate(story.事件):
            if ev.类型 not in ("历史会话", "当前会话"):
                continue
            disc_brief = (
                json.dumps([r.model_dump() for r in ev.可按需披露], ensure_ascii=False)
                if ev.可按需披露
                else "无"
            )
            ref_brief = json.dumps(
                [a.model_dump() for a in ev.参考动作], ensure_ascii=False
            )
            mem_brief = ev.记忆解决说明 or json.dumps(
                ev.预期记忆变化.model_dump(), ensure_ascii=False
            )
            prompt = DYNAMIC_SESSION_USER_TEMPLATE.format(
                story_name=story.名称,
                is_cold_start=is_cold,
                event_kind=ev.类型,
                input_modality=ev.输入形态,
                style_hint=style,
                business_brief=json.dumps(ev.内容, ensure_ascii=False),
                memory_brief=mem_brief,
                disclosure_brief=disc_brief,
                ref_actions_brief=ref_brief,
            )
            requests.append(
                {
                    "model": model,
                    "system": DYNAMIC_SESSION_SYSTEM_PROMPT,
                    "user": prompt,
                    "max_tokens": 900,
                    "temperature": 0.5,
                    "tag": f"{story.故事线编号}_{ev.编号}",
                }
            )
            targets.append((s_idx, e_idx))

    responses = client.batch_call_json(requests)
    rendered = [copy.deepcopy(st) for st, _ in skeletons]

    for (s_idx, e_idx), resp in zip(targets, responses, strict=True):
        ev = rendered[s_idx].事件[e_idx]
        utt = str(resp.get("user_utterance") or "").strip()
        if utt and ev.输入形态 == "自然语言":
            ev.内容 = utt
        disc_map = resp.get("disclosure_replies") or {}
        if isinstance(disc_map, dict):
            for rule in ev.可按需披露:
                r_txt = str(disc_map.get(rule.字段) or "").strip()
                if r_txt:
                    rule.回复值 = r_txt
        raw_replies = resp.get("agent_turn_replies") or []
        agent_replies = [str(x) for x in raw_replies] if isinstance(raw_replies, list) else []
        ev.参考对话 = _assemble_reference_dialogue(ev, agent_replies)
        if str(resp.get("design_intent") or "").strip():
            ev.题目设计用意 = str(resp["design_intent"]).strip()
        if str(resp.get("simulator_prompt") or "").strip():
            ev.动态模拟提示词 = str(resp["simulator_prompt"]).strip()

    return [DynamicStory.model_validate(st.model_dump()) for st in rendered]


def verify_rendered_stories(stories: list[DynamicStory]) -> list[dict[str, Any]]:
    """Validate >=60% ticket ratio, 3GPP Opt-1 format, and 3 execution modes on every story."""
    reports: list[dict[str, Any]] = []
    for st in stories:
        hist = [e for e in st.事件 if e.类型 != "当前会话"]
        tkt_cnt = sum(1 for e in hist if e.类型 in TICKET_EVENT_KINDS)
        tkt_ratio = round(tkt_cnt / len(hist), 4) if hist else None
        ratio_ok = True
        if hist:
            ratio_ok = len(hist) >= MIN_CONTINUOUS_HISTORY_EVENTS and (tkt_ratio or 0.0) >= MIN_TICKET_RATIO

        opt1_ok = True
        for ev in st.事件:
            if ev.输入形态 == "半结构化":
                payload = json.dumps(ev.内容, ensure_ascii=False) if isinstance(ev.内容, dict) else str(ev.内容)
                if validate_3gpp_opt1_payload(payload):
                    opt1_ok = False

        r_mem = run_story(st, reference_agent_for(st), mode="memory_only")
        r_iso = run_story(st, reference_agent_for(st), mode="isolated_readonly")
        r_cnt = run_story(st, reference_agent_for(st), mode="continuous_joint")
        attr = attribute_failure(st, reference_agent_for(st), continuous_result=r_cnt)
        reports.append(
            {
                "故事线编号": st.故事线编号,
                "名称": st.名称,
                "总事件数": len(st.事件),
                "历史事件数": len(hist),
                "历史单据数": tkt_cnt,
                "历史单据占比": tkt_ratio,
                "长度与单据占比达标": ratio_ok,
                "半结构化八键校验": opt1_ok,
                "记忆专项通过": r_mem["全部通过"],
                "独立只读通过": r_iso["全部通过"],
                "连续联合通过": r_cnt["全部通过"],
                "归因结论": attr["归因结论"],
            }
        )
    return reports
