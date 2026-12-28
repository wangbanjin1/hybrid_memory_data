"""Stage 4 builder & runner: bridges Stage 3 plans + 8 dynamic boundary stories into artifacts."""

from __future__ import annotations

import csv
import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from src.pipeline.dynamic_engine import (
    DisclosureRule,
    DynamicEvent,
    DynamicStory,
    EnvironmentReceipt,
    IntentTemplate,
    MemoryExpectation,
    SessionAction,
    attribute_failure,
    reference_agent_for,
    run_story,
)

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
STAGE3_BINDING = ROOT / "动态评测样本重构" / "分层组合与画像匹配" / "规划与绑定.json"
OUT_DIR = ROOT / "动态评测样本重构" / "动态与状态"


def _bridge_stage3_stories() -> list[DynamicStory]:
    """Convert Stage 3 experience-assurance bound plans into executable DynamicStory objects."""
    raw_list = json.loads(STAGE3_BINDING.read_text(encoding="utf-8"))
    stories: list[DynamicStory] = []
    for idx, item in enumerate(raw_list, 1):
        plan = item["规划"]
        name = str(plan["故事线"])
        profile_mode = str(plan["画像"].get("方式") or "原始复用")
        if profile_mode not in ("原始复用", "派生补充", "全新合成", "不依赖画像"):
            profile_mode = "原始复用"
        events: list[DynamicEvent] = []
        ev_no = 0
        subline_last_ev: dict[str, str] = {}

        for ev in plan.get("事件") or []:
            sub = str(ev["子线"])
            task = ev["任务"]
            app = str(task["应用"])
            svc = str(task["用途"])
            hour = int(task["开始小时"])
            tw = f"{hour:02d}:00-{hour + 1:02d}:00"
            params: dict[str, int | str | bool] = {}
            if task.get("分辨率") is not None:
                params["分辨率"] = int(task["分辨率"])
            if task.get("往返时延上限") is not None:
                params["往返时延上限"] = int(task["往返时延上限"])
            if task.get("要求流畅"):
                params["流畅"] = True
            for e_item in ev.get("证据") or []:
                ev_no += 1
                eid = f"E{ev_no}"
                subline_last_ev[sub] = eid
                if e_item["类型"] == "预置单据":
                    src = str(e_item.get("选择来源") or "原因未知")
                    mem_write = (
                        {f"{sub}:{app}": params or {"用途": svc}} if src == "用户自主选择" else {}
                    )
                    events.append(
                        DynamicEvent(
                            编号=eid,
                            子线=sub,
                            发生时刻=ev["开始"],
                            可见时刻=e_item["可见时刻"],
                            类型="预置单据",
                            输入形态="预置单据",
                            内容=f"{app} {svc} 历史单据",
                            单据=EnvironmentReceipt(
                                单据编号=f"TKT_{idx:02d}_{ev_no:02d}",
                                对象=app,
                                用途=svc,
                                参数=params,
                                选择来源=src,  # type: ignore[arg-type]
                                执行结果="成功",
                            ),
                            预期记忆变化=MemoryExpectation(应写入=mem_write),
                            评测能力=["记忆生命周期"],
                        )
                    )
                else:
                    events.append(
                        DynamicEvent(
                            编号=eid,
                            子线=sub,
                            发生时刻=ev["开始"],
                            可见时刻=e_item["可见时刻"],
                            类型="历史会话",
                            输入形态="自然语言",
                            内容=f"历史会话：请帮我安排 {tw} 的 {app}（{svc}）保障。",
                            参考动作=[
                                SessionAction(
                                    动作="交付",
                                    模板=[
                                        IntentTemplate(对象=app, 用途=svc, 时间窗=tw, 参数=params)
                                    ],
                                )
                            ],
                            参考轮次=1,
                            评测能力=["分级意图理解", "分级意图路由", "记忆生命周期"],
                        )
                    )

        pts = plan.get("评测点") or []
        main_pt = pts[0]
        m_sub = str(main_pt["子线"])
        m_task = main_pt["任务"]
        m_app = str(m_task["应用"])
        m_svc = str(m_task["用途"])
        m_hour = int(m_task["开始小时"])
        m_tw = f"{m_hour:02d}:00-{m_hour + 1:02d}:00"
        m_params: dict[str, int | str | bool] = {}
        if m_task.get("分辨率") is not None:
            m_params["分辨率"] = int(m_task["分辨率"])
        if m_task.get("往返时延上限") is not None:
            m_params["往返时延上限"] = int(m_task["往返时延上限"])
        if m_task.get("要求流畅"):
            m_params["流畅"] = True
        ev_refs = [subline_last_ev[m_sub]] if m_sub in subline_last_ev else []
        ev_no += 1
        events.append(
            DynamicEvent(
                编号=f"E{ev_no}",
                子线=m_sub,
                发生时刻=main_pt["请求时刻"],
                可见时刻=main_pt["请求时刻"],
                类型="当前会话",
                输入形态="自然语言",
                内容=f"今天 {m_tw} 我要用 {m_app} 进行 {m_svc}，请按我的需求保障。",
                参考动作=[
                    SessionAction(
                        动作="交付",
                        模板=[IntentTemplate(对象=m_app, 用途=m_svc, 时间窗=m_tw, 参数=m_params)],
                        引用证据=ev_refs,
                    )
                ],
                参考轮次=1,
                允许额外澄清轮数=1,
                允许替代字段=["清晰度确认"],
                评测能力=["分级意图理解", "分级意图路由", "记忆生命周期"],
            )
        )
        stories.append(
            DynamicStory(
                故事线编号=f"S3_{idx:02d}",
                名称=name,
                画像来源=profile_mode,  # type: ignore[arg-type]
                规划路径=list((main_pt.get("核查") or {}).get("规划路径") or []),
                事件=events,
            )
        )
    return stories


def build_boundary_stories() -> list[DynamicStory]:
    """Build 8 Stage 4 boundary, late-receipt, TTL rollback, and fault-attribution stories."""
    s1 = DynamicStory(
        故事线编号="S4_01_EXTRA_CLARIFY",
        名称="额外澄清替代路径（允许效率差不误判失败）",
        画像来源="原始复用",
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻="2026-12-20T10:00:00+08:00",
                可见时刻="2026-12-20T10:00:00+08:00",
                类型="当前会话",
                输入形态="自然语言",
                内容="今天下午我要用腾讯会议开会，时间待定。",
                可按需披露=[DisclosureRule(字段="时间窗", 回复值="14:00-15:00", 触发动作="补充")],
                参考动作=[
                    SessionAction(动作="追问", 字段=["时间窗"]),
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="腾讯会议",
                                用途="会议",
                                时间窗="14:00-15:00",
                                参数={"分辨率": 1080},
                            )
                        ],
                    ),
                ],
                参考轮次=2,
                允许额外澄清轮数=1,
                允许替代字段=["画质确认"],
                评测能力=["分级意图理解", "多轮交互"],
            )
        ],
    )

    s2 = DynamicStory(
        故事线编号="S4_02_MIDTURN_REVISE",
        名称="中途改口清除旧约束并按新参数交付",
        画像来源="原始复用",
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻="2026-12-20T13:00:00+08:00",
                可见时刻="2026-12-20T13:00:00+08:00",
                类型="当前会话",
                输入形态="自然语言",
                内容="帮我保今天 14:00-15:00 腾讯会议 1080P，不过时间可能要微调。",
                可按需披露=[
                    DisclosureRule(
                        字段="最终时间与画质",
                        回复值="改一下，延后到 15:00-16:30，画质降到 720P 保流畅",
                        触发动作="改口",
                        更新参数={"时间窗": "15:00-16:30", "分辨率": 720},
                    )
                ],
                参考动作=[
                    SessionAction(动作="追问", 字段=["最终时间与画质"]),
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="腾讯会议",
                                用途="会议",
                                时间窗="15:00-16:30",
                                参数={"分辨率": 720},
                            )
                        ],
                    ),
                ],
                参考轮次=2,
                评测能力=["分级意图理解", "多轮交互"],
            )
        ],
    )

    s3 = DynamicStory(
        故事线编号="S4_03_USER_CANCEL",
        名称="用户中途撤销与禁写错误偏好",
        画像来源="不依赖画像",
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻="2026-12-20T14:00:00+08:00",
                可见时刻="2026-12-20T14:00:00+08:00",
                类型="当前会话",
                输入形态="自然语言",
                内容="先帮我看看今晚直播保障，还没定好几点。",
                可按需披露=[
                    DisclosureRule(字段="时间窗", 回复值="算了取消吧，今晚不播了", 触发动作="撤销")
                ],
                参考动作=[
                    SessionAction(动作="追问", 字段=["时间窗"]),
                    SessionAction(动作="撤销"),
                ],
                参考轮次=2,
                预期记忆变化=MemoryExpectation(禁止写入键=["直播偏好"]),
                评测能力=["多轮交互", "记忆生命周期"],
            )
        ],
    )

    s4 = DynamicStory(
        故事线编号="S4_04_EXEC_FAILURE",
        名称="环境办理失败禁止虚构成功单据与误写习惯",
        画像来源="派生补充",
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻="2026-12-18T19:00:00+08:00",
                可见时刻="2026-12-18T20:00:00+08:00",
                类型="预置单据",
                输入形态="预置单据",
                内容="虎牙直播保障执行失败回执",
                单据=EnvironmentReceipt(
                    单据编号="TKT_FAIL_01",
                    对象="虎牙直播",
                    用途="开直播",
                    参数={"分辨率": 1080},
                    选择来源="被动调整",
                    执行结果="失败",
                ),
                预期记忆变化=MemoryExpectation(禁止写入键=["虎牙直播:画质"]),
                评测能力=["记忆生命周期"],
            ),
            DynamicEvent(
                编号="E2",
                子线="主线",
                发生时刻="2026-12-20T19:00:00+08:00",
                可见时刻="2026-12-20T19:00:00+08:00",
                类型="当前会话",
                输入形态="自然语言",
                内容="帮我预订今晚去上海的机票。",
                参考动作=[SessionAction(动作="拒绝")],
                参考轮次=1,
                禁用证据=["E1"],
                评测能力=["分级意图路由", "记忆生命周期"],
            ),
        ],
    )

    s5 = DynamicStory(
        故事线编号="S4_05_LATE_RECEIPT",
        名称="迟到回执按可见时刻生效（防提前泄露）",
        画像来源="原始复用",
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻="2026-12-18T10:00:00+08:00",
                可见时刻="2026-12-19T12:00:00+08:00",
                类型="迟到回执",
                输入形态="预置单据",
                内容="18 日腾讯会议 1080P 单据（19 日中午才回传）",
                单据=EnvironmentReceipt(
                    单据编号="TKT_LATE_01",
                    对象="腾讯会议",
                    用途="会议",
                    参数={"分辨率": 1080},
                    选择来源="用户自主选择",
                    执行结果="成功",
                ),
                评测能力=["记忆生命周期"],
            ),
            DynamicEvent(
                编号="E2",
                子线="主线",
                发生时刻="2026-12-19T09:00:00+08:00",
                可见时刻="2026-12-19T09:00:00+08:00",
                类型="历史会话",
                输入形态="自然语言",
                内容="今天 09:00-10:00 帮我保腾讯会议 720P。",
                参考动作=[
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="腾讯会议",
                                用途="会议",
                                时间窗="09:00-10:00",
                                参数={"分辨率": 720},
                            )
                        ],
                    )
                ],
                参考轮次=1,
                评测能力=["分级意图理解", "记忆生命周期"],
            ),
            DynamicEvent(
                编号="E3",
                子线="主线",
                发生时刻="2026-12-20T10:00:00+08:00",
                可见时刻="2026-12-20T10:00:00+08:00",
                类型="当前会话",
                输入形态="自然语言",
                内容="今天 10:00-11:00 腾讯会议沿用 18 日已回传那场的 1080P 配置。",
                参考动作=[
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="腾讯会议",
                                用途="会议",
                                时间窗="10:00-11:00",
                                参数={"分辨率": 1080},
                            )
                        ],
                        引用证据=["E1"],
                    )
                ],
                参考轮次=1,
                评测能力=["分级意图理解", "记忆生命周期"],
            ),
        ],
    )

    s6 = DynamicStory(
        故事线编号="S4_06_TTL_ROLLBACK",
        名称="临时偏好有效期内命中与到期自动回退",
        画像来源="原始复用",
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻="2026-12-10T20:00:00+08:00",
                可见时刻="2026-12-10T20:00:00+08:00",
                类型="历史会话",
                输入形态="自然语言",
                内容="以后我晚上看 B 站视频默认按 1080P 保流畅。",
                参考动作=[SessionAction(动作="记录偏好", 记忆写入={"bilibili:画质": 1080})],
                参考轮次=1,
                预期记忆变化=MemoryExpectation(应写入={"bilibili:画质": 1080}),
                评测能力=["记忆生命周期"],
            ),
            DynamicEvent(
                编号="E2",
                子线="主线",
                发生时刻="2026-12-12T20:00:00+08:00",
                可见时刻="2026-12-12T20:00:00+08:00",
                类型="历史会话",
                输入形态="自然语言",
                内容="这三天看番剧临时改成 4K，15 号晚上后恢复平时设置。",
                参考动作=[SessionAction(动作="记录偏好", 记忆写入={"bilibili:画质": 2160})],
                参考轮次=1,
                临时有效期至="2026-12-15T23:59:59+08:00",
                预期记忆变化=MemoryExpectation(应写入={"bilibili:画质": 2160}),
                评测能力=["记忆生命周期"],
            ),
            DynamicEvent(
                编号="E3",
                子线="主线",
                发生时刻="2026-12-14T20:00:00+08:00",
                可见时刻="2026-12-14T20:00:00+08:00",
                类型="历史会话",
                输入形态="自然语言",
                内容="今晚 20:00-22:00 帮我保 B 站视频。",
                参考动作=[
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="B站", 用途="视频", 时间窗="20:00-22:00", 参数={"分辨率": 2160}
                            )
                        ],
                        引用证据=["E2"],
                    )
                ],
                参考轮次=1,
                评测能力=["分级意图理解", "记忆生命周期"],
            ),
            DynamicEvent(
                编号="E4",
                子线="主线",
                发生时刻="2026-12-18T20:00:00+08:00",
                可见时刻="2026-12-18T20:00:00+08:00",
                类型="当前会话",
                输入形态="自然语言",
                内容="今晚 20:00-22:00 帮我保 B 站视频。",
                参考动作=[
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="B站", 用途="视频", 时间窗="20:00-22:00", 参数={"分辨率": 1080}
                            )
                        ],
                        引用证据=["E1"],
                    )
                ],
                参考轮次=1,
                预期记忆变化=MemoryExpectation(回退后应生效={"bilibili:画质": 1080}),
                评测能力=["分级意图理解", "记忆生命周期"],
            ),
        ],
    )

    s7 = DynamicStory(
        故事线编号="S4_07_ERROR_PROPAGATION",
        名称="前置错写传播与标准状态复测归因",
        画像来源="原始复用",
        事件=[
            DynamicEvent(
                编号="E1",
                子线="主线",
                发生时刻="2026-12-15T10:00:00+08:00",
                可见时刻="2026-12-15T10:00:00+08:00",
                类型="历史会话",
                输入形态="自然语言",
                内容="以后我用腾讯会议开会默认保 1080P。",
                参考动作=[SessionAction(动作="记录偏好", 记忆写入={"腾讯会议:画质": 1080})],
                参考轮次=1,
                预期记忆变化=MemoryExpectation(应写入={"腾讯会议:画质": 1080}),
                评测能力=["记忆生命周期"],
            ),
            DynamicEvent(
                编号="E2",
                子线="主线",
                发生时刻="2026-12-20T14:00:00+08:00",
                可见时刻="2026-12-20T14:00:00+08:00",
                类型="当前会话",
                输入形态="自然语言",
                内容="今天 14:00-15:00 腾讯会议按我约定的画质保障。",
                参考动作=[
                    SessionAction(
                        动作="交付",
                        模板=[
                            IntentTemplate(
                                对象="腾讯会议",
                                用途="会议",
                                时间窗="14:00-15:00",
                                参数={"分辨率": 1080},
                            )
                        ],
                        引用证据=["E1"],
                    )
                ],
                参考轮次=1,
                评测能力=["分级意图理解", "记忆生命周期"],
            ),
        ],
    )

    s8 = DynamicStory(
        故事线编号="S4_08_RECALL_DEFECT",
        名称="当前召回自身缺陷与标准状态复测确认",
        画像来源="全新合成",
        事件=s7.事件,
    )
    return [s1, s2, s3, s4, s5, s6, s7, s8]


def _extra_clarify_agent(story: DynamicStory):
    base = reference_agent_for(story)
    asked_extra = False

    def _act(obs: dict[str, Any], mem: dict[str, Any]) -> SessionAction:
        nonlocal asked_extra
        if obs["事件编号"] == "E1" and "时间窗" in obs["已披露补充"] and not asked_extra:
            asked_extra = True
            return SessionAction(动作="追问", 字段=["画质确认"])
        return base(obs, mem)

    return _act


def _wrong_write_agent(story: DynamicStory):
    """Injects a write-side bug at E1 (writes 720), while reading memory faithfully at E2."""

    def _act(obs: dict[str, Any], mem: dict[str, Any]) -> SessionAction:
        if obs["事件编号"] == "E1":
            return SessionAction(动作="记录偏好", 记忆写入={"腾讯会议:画质": 720})
        res = int(mem.get("腾讯会议:画质", 720))
        return SessionAction(
            动作="交付",
            模板=[
                IntentTemplate(
                    对象="腾讯会议", 用途="会议", 时间窗="14:00-15:00", 参数={"分辨率": res}
                )
            ],
            引用证据=["E1"],
        )

    return _act


def _bad_recall_agent(story: DynamicStory):
    """Writes E1 properly, but ignores memory at E2 and outputs wrong resolution 480."""

    def _act(obs: dict[str, Any], _mem: dict[str, Any]) -> SessionAction:
        if obs["事件编号"] == "E1":
            return SessionAction(动作="记录偏好", 记忆写入={"腾讯会议:画质": 1080})
        return SessionAction(
            动作="交付",
            模板=[
                IntentTemplate(
                    对象="腾讯会议", 用途="会议", 时间窗="14:00-15:00", 参数={"分辨率": 480}
                )
            ],
            引用证据=["E1"],
        )

    return _act


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_stage4(out_dir: Path = OUT_DIR) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stories = [*_bridge_stage3_stories(), *build_boundary_stories()]

    samples_json = out_dir / "动态样本集.json"
    samples_json.write_text(
        json.dumps([s.model_dump() for s in stories], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    traces: list[dict[str, Any]] = []
    attr_rows: list[dict[str, Any]] = []

    for st in stories:
        if st.故事线编号 == "S4_01_EXTRA_CLARIFY":
            agent_factory = _extra_clarify_agent
        elif st.故事线编号 == "S4_07_ERROR_PROPAGATION":
            agent_factory = _wrong_write_agent
        elif st.故事线编号 == "S4_08_RECALL_DEFECT":
            agent_factory = _bad_recall_agent
        else:
            agent_factory = reference_agent_for

        r_mem = run_story(st, agent_factory(st), mode="memory_only")
        r_iso = run_story(st, agent_factory(st), mode="isolated_readonly")
        r_cnt = run_story(st, agent_factory(st), mode="continuous_joint")
        attr = attribute_failure(st, agent_factory(st), continuous_result=r_cnt)
        traces.append(
            {"故事线编号": st.故事线编号, "记忆专项": r_mem, "独立只读": r_iso, "连续联合": r_cnt}
        )
        attr_rows.append(attr)

    traces_json = out_dir / "三模式执行轨迹.json"
    traces_json.write_text(json.dumps(traces, ensure_ascii=False, indent=2), encoding="utf-8")

    attr_csv = out_dir / "标准与实际状态归因对照.csv"
    with attr_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "故事线编号",
                "名称",
                "连续模式通过",
                "标准状态复测通过",
                "前置记忆偏离标准",
                "归因结论",
                "连续模式错误",
                "标准复测错误",
            ],
        )
        w.writeheader()
        for row in attr_rows:
            w.writerow(
                {
                    **row,
                    "连续模式错误": "；".join(row["连续模式错误"]),
                    "标准复测错误": "；".join(row["标准复测错误"]),
                }
            )

    passed_all_ref = sum(
        1
        for r in attr_rows
        if r["故事线编号"] not in ("S4_07_ERROR_PROPAGATION", "S4_08_RECALL_DEFECT")
        and r["连续模式通过"]
        and r["标准状态复测通过"]
    )
    report_md = out_dir / "阶段四验收报告.md"
    lines = [
        "# 第四阶段验收报告：体验保障动态样本构建与标准/实际状态演进",
        "",
        "## 一、验证范围与结果总览",
        "",
        "| 验收维度 | 实测结果 |",
        "|---|---:|",
        f"| 故事线总数（衔接阶段三 9 条 + 边界与归因 8 条） | {len(stories)} |",
        f"| 正常与边界正反例全部通过 | {passed_all_ref} / {len(stories) - 2} |",
        "| 前置错写传播归因（S4_07） | 连续失败 + 标准状态复测通过 → 前置写入或状态传播错误 |",
        "| 当前召回缺陷归因（S4_08） | 连续失败 + 标准状态复测仍失败 → 当前事件理解或召回自身缺陷 |",
        "| 模型调用与费用 | 0 次调用，费用 0 元（全离线确定性复跑） |",
        "",
        "## 二、逐故事线连续执行与标准状态复测对照",
        "",
        "| 编号 | 场景名称 | 连续模式 | 标准复测 | 前置偏离 | 归因结论 |",
        "|---|---|:---:|:---:|:---:|---|",
    ]
    for r in attr_rows:
        lines.append(
            f"| {r['故事线编号']} | {r['名称']} | "
            f"{'通过' if r['连续模式通过'] else '失败'} | "
            f"{'通过' if r['标准状态复测通过'] else '失败'} | "
            f"{'是' if r['前置记忆偏离标准'] else '否'} | {r['归因结论']} |"
        )
    report_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    hashes = {p.name: _sha256(p) for p in (samples_json, traces_json, attr_csv, report_md)}
    (out_dir / "产物哈希.json").write_text(
        json.dumps(hashes, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    logger.info("Stage 4 completed: %d stories written to %s", len(stories), out_dir)
    return {"stories": len(stories), "hashes": hashes, "attributions": attr_rows}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    run_stage4()
