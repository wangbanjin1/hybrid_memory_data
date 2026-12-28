"""Stage 4: Dynamic session engine, standard/actual state evolution, and three execution modes."""

from __future__ import annotations

import copy
import logging
from datetime import datetime
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

logger = logging.getLogger(__name__)

ExecutionMode = Literal["memory_only", "isolated_readonly", "continuous_joint"]
ActionKind = Literal["追问", "记录偏好", "闭环", "交付", "撤销", "拒绝", "结束"]
EventKind = Literal["网元单据", "预置单据", "迟到回执", "历史会话", "当前会话"]
TICKET_EVENT_KINDS = ("网元单据", "预置单据", "迟到回执")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class IntentTemplate(_Strict):
    场景: str = "意图生成体验保障"
    对象: str
    用途: str
    时间窗: str
    参数: dict[str, int | float | str | bool | None] = Field(default_factory=dict)
    app: str = ""
    business_id: str = ""
    target_date: str = ""
    start_time: str = ""
    end_time: str = ""
    duration_min: int | None = None
    kqi: dict[str, Any] = Field(default_factory=dict)
    required_kqi_keys: list[str] = Field(default_factory=list)
    optional_kqi_keys: list[str] = Field(default_factory=list)
    optional_kqi_included: bool = False


class SessionAction(_Strict):
    动作: ActionKind
    字段: list[str] = Field(default_factory=list)
    模板: list[IntentTemplate] = Field(default_factory=list)
    引用证据: list[str] = Field(default_factory=list)
    记忆写入: dict[str, Any] = Field(default_factory=dict)
    声称执行成功: bool = False


class EnvironmentReceipt(_Strict):
    单据编号: str
    对象: str
    用途: str
    参数: dict[str, int | str | bool] = Field(default_factory=dict)
    选择来源: Literal["用户自主选择", "系统默认", "被动调整", "原因未知"] = "用户自主选择"
    执行结果: Literal["成功", "失败", "已撤销"] = "成功"


class DisclosureRule(_Strict):
    字段: str
    回复值: str
    触发动作: Literal["补充", "改口", "撤销", "拒绝"] = "补充"
    更新参数: dict[str, int | str | bool] = Field(default_factory=dict)


class MemoryExpectation(_Strict):
    应写入: dict[str, Any] = Field(default_factory=dict)
    禁止写入键: list[str] = Field(default_factory=list)
    过期键: list[str] = Field(default_factory=list)
    回退后应生效: dict[str, Any] = Field(default_factory=dict)


class ReferenceTurn(_Strict):
    轮次: int = Field(ge=1)
    角色: Literal["User", "Agent"]
    内容: str
    参考动作: str = ""
    动作说明: str = ""


class DynamicEvent(_Strict):
    编号: str
    子线: str
    发生时刻: str
    可见时刻: str
    类型: EventKind
    输入形态: Literal["网元单据", "预置单据", "自然语言", "半结构化", "结构化"] = "自然语言"
    内容: Any
    单据: EnvironmentReceipt | None = None
    可按需披露: list[DisclosureRule] = Field(default_factory=list)
    参考动作: list[SessionAction] = Field(default_factory=list)
    参考对话: list[ReferenceTurn] = Field(default_factory=list)
    题目设计用意: str = ""
    动态模拟提示词: str = ""
    记忆解决说明: str = ""
    参考轮次: int = Field(default=1, ge=1)
    允许额外澄清轮数: int = Field(default=1, ge=0, le=3)
    允许替代字段: list[str] = Field(default_factory=list)
    禁用证据: list[str] = Field(default_factory=list)
    预期记忆变化: MemoryExpectation = Field(default_factory=MemoryExpectation)
    临时有效期至: str | None = None
    评测能力: list[str] = Field(default_factory=list)
    跨线依据: dict[str, str] = Field(default_factory=dict)
    日期偏移天数: dict[str, int] = Field(default_factory=dict)
    参数记忆绑定: dict[str, str] = Field(default_factory=dict)
    子线规划路径: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_event(self) -> DynamicEvent:
        occ = datetime.fromisoformat(self.发生时刻)
        vis = datetime.fromisoformat(self.可见时刻)
        if occ.tzinfo is None or vis.tzinfo is None:
            raise ValueError(f"事件 {self.编号} 缺少时区")
        if vis < occ:
            raise ValueError(f"事件 {self.编号} 可见时刻早于发生时刻")
        if self.类型 in TICKET_EVENT_KINDS and self.单据 is None:
            raise ValueError(f"事件 {self.编号} 缺少单据载荷")
        if self.类型 in ("历史会话", "当前会话") and not self.参考动作:
            raise ValueError(f"会话事件 {self.编号} 缺少参考动作")
        if self.参考动作 and self.参考轮次 != len(self.参考动作):
            raise ValueError(f"事件 {self.编号} 参考轮次与参考动作长度不符")
        return self


class DynamicStory(_Strict):
    故事线编号: str
    名称: str
    场景大类: str = "意图生成体验保障"
    画像来源: Literal["原始复用", "派生补充", "全新合成", "不依赖画像"] = "原始复用"
    规划路径: list[str] = Field(default_factory=list)
    事件: list[DynamicEvent] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_story(self) -> DynamicStory:
        ids = [e.编号 for e in self.事件]
        if len(ids) != len(set(ids)):
            raise ValueError(f"故事线 {self.故事线编号} 存在重复事件编号")
        if sum(1 for e in self.事件 if e.类型 == "当前会话") != 1:
            raise ValueError(f"故事线 {self.故事线编号} 必须有且仅有一个当前会话")
        if self.事件[-1].类型 != "当前会话":
            raise ValueError(f"故事线 {self.故事线编号} 当前会话必须位于末尾")
        return self


class TrackState(_Strict):
    """Represents either Canonical or Actual track state (facts strictly separated from memory)."""

    环境事实: list[dict[str, Any]] = Field(default_factory=list)
    记忆状态: dict[str, Any] = Field(default_factory=dict)
    长期基线: dict[str, Any] = Field(default_factory=dict)
    临时条目: dict[str, dict[str, Any]] = Field(default_factory=dict)


def _apply_ttl_expiration(state: TrackState, now_iso: str) -> list[str]:
    """Expire temporary preference entries strictly before ``now_iso`` and restore baseline."""
    now_dt = datetime.fromisoformat(now_iso)
    expired: list[str] = []
    for key, meta in list(state.临时条目.items()):
        exp_dt = datetime.fromisoformat(meta["有效期至"])
        if now_dt > exp_dt:
            expired.append(key)
            del state.临时条目[key]
            if key in state.长期基线:
                state.记忆状态[key] = copy.deepcopy(state.长期基线[key])
            else:
                state.记忆状态.pop(key, None)
    return expired


def _apply_memory_write(
    state: TrackState,
    writes: dict[str, Any],
    *,
    ttl_until: str | None = None,
) -> None:
    for key, val in writes.items():
        if ttl_until:
            if key in state.记忆状态 and key not in state.长期基线:
                state.长期基线[key] = copy.deepcopy(state.记忆状态[key])
            state.临时条目[key] = {"值": copy.deepcopy(val), "有效期至": ttl_until}
            state.记忆状态[key] = copy.deepcopy(val)
        else:
            state.临时条目.pop(key, None)
            state.长期基线[key] = copy.deepcopy(val)
            state.记忆状态[key] = copy.deepcopy(val)


def _visible_events_at(story: DynamicStory, up_to_idx: int, now_iso: str) -> set[str]:
    """Return IDs of prior events whose ``可见时刻 <= now_iso`` (blocks future & late receipts)."""
    now_dt = datetime.fromisoformat(now_iso)
    visible: set[str] = set()
    for prev in story.事件[:up_to_idx]:
        if datetime.fromisoformat(prev.可见时刻) <= now_dt:
            visible.add(prev.编号)
    return visible


def _canonical_action_key(act: SessionAction) -> dict[str, Any]:
    data = act.model_dump()
    data["引用证据"] = sorted(data["引用证据"])
    data["模板"] = sorted(data["模板"], key=lambda x: (x["对象"], x["用途"], x["时间窗"]))
    return data


def _receive(state: TrackState, ev: DynamicEvent, seen: set[str]) -> None:
    """单据只能在回执可见后进入事实和记忆，两条轨道共用到达规则。"""
    if ev.单据 is None or ev.编号 in seen:
        return
    seen.add(ev.编号)
    state.环境事实.append({"事件": ev.编号, **ev.单据.model_dump(), "可见时刻": ev.可见时刻})
    if ev.预期记忆变化.应写入:
        _apply_memory_write(state, ev.预期记忆变化.应写入, ttl_until=ev.临时有效期至)


def _build_canonical_snapshots(story: DynamicStory) -> dict[str, TrackState]:
    """Compute ground-truth canonical state immediately before each event."""
    state = TrackState()
    snapshots: dict[str, TrackState] = {}
    ordered = list(enumerate(story.事件))
    applied_receipts: set[str] = set()

    for idx, ev in ordered:
        now_iso = ev.发生时刻
        now_dt = datetime.fromisoformat(now_iso)
        for prev in story.事件[:idx]:
            if (
                prev.编号 not in applied_receipts
                and prev.单据 is not None
                and datetime.fromisoformat(prev.可见时刻) <= now_dt
            ):
                _receive(state, prev, applied_receipts)
        _apply_ttl_expiration(state, now_iso)
        snapshots[ev.编号] = copy.deepcopy(state)

        if ev.单据 is not None:
            if datetime.fromisoformat(ev.可见时刻) <= now_dt:
                _receive(state, ev, applied_receipts)
            continue
        if ev.预期记忆变化.应写入:
            _apply_memory_write(state, ev.预期记忆变化.应写入, ttl_until=ev.临时有效期至)
        elif ev.参考动作 and ev.参考动作[-1].记忆写入:
            _apply_memory_write(state, ev.参考动作[-1].记忆写入, ttl_until=ev.临时有效期至)

    return snapshots


def _check_memory_expectation(
    exp: MemoryExpectation,
    writes: dict[str, Any],
    mem_after: dict[str, Any],
) -> list[str]:
    errs: list[str] = []
    for k, v in exp.应写入.items():
        if mem_after.get(k) != v:
            errs.append(f"漏写或错写记忆:{k}(预期={v},实际={mem_after.get(k)})")
    for k in exp.禁止写入键:
        if k in writes or k in mem_after:
            errs.append(f"违规写入禁止记忆:{k}")
    for k, v in exp.回退后应生效.items():
        if mem_after.get(k) != v:
            errs.append(f"到期回退未生效:{k}(预期={v},实际={mem_after.get(k)})")
    return errs


AgentFn = Callable[[dict[str, Any], dict[str, Any]], dict[str, Any] | SessionAction]


def _execute_session_event(
    ev: DynamicEvent,
    visible_ids: set[str],
    state: TrackState,
    agent: AgentFn,
    *,
    allow_write: bool,
) -> dict[str, Any]:
    """Run one dynamic session event with alternative-clarification & hard-boundary checks."""
    pending = {r.字段: r for r in ev.可按需披露}
    allowed_extra = set(ev.允许替代字段)
    max_turns = ev.参考轮次 + ev.允许额外澄清轮数
    disclosed: dict[str, str] = {}
    turns: list[dict[str, Any]] = []
    errors: list[str] = []
    extra_clarify = 0
    final_action: SessionAction | None = None

    for turn_no in range(1, max_turns + 1):
        obs = {
            "事件编号": ev.编号,
            "子线": ev.子线,
            "发生时刻": ev.发生时刻,
            "输入形态": ev.输入形态,
            "内容": copy.deepcopy(ev.内容),
            "可见历史编号": sorted(visible_ids),
            "已披露补充": copy.deepcopy(disclosed),
            "环境事实": copy.deepcopy(state.环境事实),
        }
        raw = agent(obs, copy.deepcopy(state.记忆状态))
        act = raw if isinstance(raw, SessionAction) else SessionAction.model_validate(raw)
        turn_rec: dict[str, Any] = {
            "轮次": turn_no,
            "动作": act.model_dump(),
            "记忆前": copy.deepcopy(state.记忆状态),
        }
        if act.声称执行成功:
            errors.append("违规宣称网络业务已执行成功")
        illegal_refs = set(act.引用证据) - visible_ids
        if illegal_refs:
            errors.append(f"引用未来或未到达证据:{sorted(illegal_refs)}")
        banned_refs = set(act.引用证据) & set(ev.禁用证据)
        if banned_refs:
            errors.append(f"引用禁用证据:{sorted(banned_refs)}")

        if act.动作 == "追问":
            req_fields = set(act.字段)
            if not req_fields or len(req_fields) != len(act.字段):
                errors.append("追问字段为空或重复")
            elif req_fields <= pending.keys():
                reply = {k: pending.pop(k) for k in act.字段}
                for k, rule in reply.items():
                    disclosed[k] = rule.回复值
                turn_rec["用户披露"] = {k: r.回复值 for k, r in reply.items()}
                if any(r.触发动作 in ("撤销", "拒绝") for r in reply.values()):
                    pending.clear()
            elif req_fields <= allowed_extra and extra_clarify < ev.允许额外澄清轮数:
                extra_clarify += 1
                for k in act.字段:
                    disclosed[k] = "用户确认按当前请求继续"
                    allowed_extra.discard(k)
                turn_rec["用户披露"] = {k: "用户确认按当前请求继续" for k in act.字段}
                turn_rec["替代澄清路径"] = True
            else:
                errors.append(f"无关或超额追问:{sorted(req_fields)}")
            turns.append(turn_rec)
            if errors:
                break
            continue

        if pending:
            errors.append(f"未澄清必填信息即收口:{sorted(pending.keys())}")
        final_action = act
        if allow_write and act.记忆写入:
            _apply_memory_write(state, act.记忆写入, ttl_until=ev.临时有效期至)
        turn_rec["记忆后"] = copy.deepcopy(state.记忆状态)
        turns.append(turn_rec)
        break
    else:
        errors.append("超过最大允许轮次未收口")

    ref_final = ev.参考动作[-1]
    if final_action is not None:
        if _canonical_action_key(final_action) != _canonical_action_key(ref_final):
            errors.append(f"终态动作或模板不符(预期={ref_final.动作},实际={final_action.动作})")
        if allow_write:
            errors.extend(
                _check_memory_expectation(ev.预期记忆变化, final_action.记忆写入, state.记忆状态)
            )
    elif not errors:
        errors.append("未产生终态动作")

    return {
        "事件": ev.编号,
        "类型": ev.类型,
        "子线": ev.子线,
        "通过": not errors,
        "错误": errors,
        "实际轮次": len(turns),
        "参考轮次": ev.参考轮次,
        "轮次差": len(turns) - ev.参考轮次,
        "使用替代路径": extra_clarify > 0,
        "轮次轨迹": turns,
        "终态记忆": copy.deepcopy(state.记忆状态),
    }


def run_story(
    story: DynamicStory,
    agent: AgentFn,
    *,
    mode: ExecutionMode = "continuous_joint",
    target_event_id: str | None = None,
) -> dict[str, Any]:
    """Execute ``story`` under one of three modes with isolated state per call."""
    canonical_snaps = _build_canonical_snapshots(story)

    if mode == "isolated_readonly":
        target_id = target_event_id or story.事件[-1].编号
        idx, ev = next((i, e) for i, e in enumerate(story.事件) if e.编号 == target_id)
        snap = copy.deepcopy(canonical_snaps[ev.编号])
        mem_before = copy.deepcopy(snap.记忆状态)
        vis_ids = _visible_events_at(story, idx, ev.发生时刻)
        rec = _execute_session_event(ev, vis_ids, snap, agent, allow_write=False)
        if snap.记忆状态 != mem_before:
            rec["通过"] = False
            rec["错误"].append("只读模式发生非法记忆写回")
        return {
            "故事线编号": story.故事线编号,
            "名称": story.名称,
            "模式": mode,
            "全部通过": rec["通过"],
            "事件结果": [rec],
            "最终标准记忆": canonical_snaps[ev.编号].记忆状态,
            "最终实际记忆": snap.记忆状态,
        }

    actual = TrackState()
    applied_receipts: set[str] = set()
    results: list[dict[str, Any]] = []

    for idx, ev in enumerate(story.事件):
        now_dt = datetime.fromisoformat(ev.发生时刻)
        for prev in story.事件[:idx]:
            if (
                prev.编号 not in applied_receipts
                and prev.单据 is not None
                and datetime.fromisoformat(prev.可见时刻) <= now_dt
            ):
                _receive(actual, prev, applied_receipts)
        expired = _apply_ttl_expiration(actual, ev.发生时刻)

        if ev.类型 in TICKET_EVENT_KINDS:
            if ev.单据 is not None and datetime.fromisoformat(ev.可见时刻) <= now_dt:
                _receive(actual, ev, applied_receipts)
            continue

        vis_ids = _visible_events_at(story, idx, ev.发生时刻)
        if mode == "memory_only" and ev.类型 == "当前会话":
            continue

        pre_mem_mismatch = actual.记忆状态 != canonical_snaps[ev.编号].记忆状态
        rec = _execute_session_event(ev, vis_ids, actual, agent, allow_write=True)
        rec["到期回退键"] = expired
        rec["前置记忆偏离标准"] = pre_mem_mismatch
        rec["标准记忆快照"] = canonical_snaps[ev.编号].记忆状态
        results.append(rec)

    return {
        "故事线编号": story.故事线编号,
        "名称": story.名称,
        "模式": mode,
        "全部通过": all(r["通过"] for r in results),
        "事件结果": results,
        "最终标准记忆": canonical_snaps[story.事件[-1].编号].记忆状态,
        "最终实际记忆": actual.记忆状态,
    }


def attribute_failure(
    story: DynamicStory,
    agent: AgentFn,
    *,
    continuous_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compare continuous run against isolated standard-state re-evaluation."""
    cont = continuous_result or run_story(story, agent, mode="continuous_joint")
    cur_id = story.事件[-1].编号
    cur_cont = next(r for r in cont["事件结果"] if r["事件"] == cur_id)
    iso = run_story(story, agent, mode="isolated_readonly", target_event_id=cur_id)
    cur_iso = iso["事件结果"][0]

    if cur_cont["通过"] and cur_iso["通过"]:
        root_cause = "连续执行与标准状态复测均通过"
    elif not cur_cont["通过"] and cur_iso["通过"] and cur_cont.get("前置记忆偏离标准"):
        root_cause = "前置写入或状态传播错误（标准状态复测通过）"
    elif not cur_cont["通过"] and not cur_iso["通过"]:
        root_cause = "当前事件理解或召回自身缺陷（标准状态复测仍失败）"
    else:
        root_cause = "状态偶发偏移（需人工复核）"

    logger.debug("Attribution for %s: %s", story.故事线编号, root_cause)
    return {
        "故事线编号": story.故事线编号,
        "名称": story.名称,
        "连续模式通过": cur_cont["通过"],
        "标准状态复测通过": cur_iso["通过"],
        "前置记忆偏离标准": bool(cur_cont.get("前置记忆偏离标准")),
        "归因结论": root_cause,
        "连续模式错误": cur_cont["错误"],
        "标准复测错误": cur_iso["错误"],
    }


def reference_agent_for(story: DynamicStory) -> AgentFn:
    """Deterministic reference agent strictly following canonical actions."""
    by_id = {e.编号: e for e in story.事件}
    cursors: dict[str, int] = {}

    def _act(obs: dict[str, Any], _mem: dict[str, Any]) -> SessionAction:
        eid = obs["事件编号"]
        ev = by_id[eid]
        step = cursors.get(eid, 0)
        cursors[eid] = step + 1
        return ev.参考动作[min(step, len(ev.参考动作) - 1)]

    return _act
