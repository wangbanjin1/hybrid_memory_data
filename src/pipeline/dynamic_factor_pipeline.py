"""End-to-end factor-driven planning, 6D persona matching/synthesis, independent evidence
sufficiency auditing, and real QC gates for Stage 4 dynamic evaluation stories.

Connects:
  1. ``src.assessment_plan.profile_trial`` recursive factor-tree routing (100% real leaf paths)
  2. 6-dimension persona demand derivation, 300-user ranking, and genuine conditional synthesis
  3. Independent evidence sufficiency verification (catches counterfactual destruction)
  4. Data-driven task matching & real QC gate reporting (zero hardcoded pass flags or task maps)
"""

from __future__ import annotations

import copy
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from src.assessment_plan import profile_trial as pt
from src.assessment_plan.factors import TASKS
from src.pipeline.dynamic_engine import (
    TICKET_EVENT_KINDS,
    DynamicStory,
    attribute_failure,
    reference_agent_for,
    run_story,
)
from src.pipeline.dynamic_llm_generator import MIN_CONTINUOUS_HISTORY_EVENTS, MIN_TICKET_RATIO
from src.pipeline.material_pool import validate_3gpp_opt1_payload
from src.pipeline.rolling_profile_builder import load_full_persona_pool
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
RAW_PROFILES_PATH = ROOT / "data" / "raw" / "user_profiles.json"

APP_CN_MAP = {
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

TASK_METADATA: dict[str, tuple[str, str, str]] = {
    "I2_POS_CLARIFY_MISSING": ("缺参慢路径精准追问", "I2.1", "I2"),
    "F1_POS_QUALITY_FILTER": ("运行质量（顺畅/排除卡顿）筛选指代", "I1.3", "F1"),
    "M2_POS_AFTER_TTL_OR_UPDATE": ("到期回退与对话更新覆盖旧值", "I1.3", "M2"),
    "I3_POS_MIDTURN_REVISE": ("中途改口清除旧约束并重算", "I3.5", "I3"),
    "F2_POS_PERIODIC_RESTORE": ("周期偏好复用（工作日及扩展周期）", "I1.3", "F2"),
    "M1_POS_FREQ_HABIT": ("高频自主习惯稳定沉淀与召回", "I1.3", "M1"),
    "M1_NEG_CONSULT_REJECT": ("未执行纯咨询不误写入记忆", "", "M1"),
    "I3_NEG_OOD_REFUSAL": ("域外诉求拒识与边界说明", "I1.4", "I3"),
    "M2_POS_DURING_TTL": ("短期临时偏好有效期内命中", "", "M2"),
}


def load_raw_persona_pool() -> list[dict[str, Any]]:
    """Load the 300-user raw observation pool expected by ``profile_trial.match``."""
    data = json.loads(RAW_PROFILES_PATH.read_text(encoding="utf-8-sig"))
    return data if isinstance(data, list) else data.get("users", [])


def validate_leaf_paths(paths: list[str]) -> list[str]:
    """Verify every path exists in ``因子树/因子树.json`` and terminates at a real leaf."""
    errors: list[str] = []
    if not paths:
        return ["EMPTY_PLANNING_PATHS"]
    for p in paths:
        node = pt.NODES.get(p)
        if node is None:
            errors.append(f"UNKNOWN_FACTOR_PATH:{p}")
        elif node.get("状态") in ("预留扩展", "待审核"):
            errors.append(f"INACTIVE_FACTOR_PATH:{p}")
        elif node.get("子项"):
            errors.append(f"NON_LEAF_FACTOR_PATH:{p}")
        elif node.get("类型") not in ("叶子", "取值"):
            errors.append(f"INVALID_LEAF_TYPE:{p}({node.get('类型')})")
    return errors


def route_story_leaf_paths(
    plan: pt.Plan,
    *,
    input_mode: str,
    rounds: int,
    requires_memory: bool,
    history_modes: tuple[str, ...] = ("自然语言",),
    episodic: bool = False,
    extra_routes: list[tuple[str, dict[str, Any] | None]] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Run real recursive routing over ``因子树/因子树.json`` and return (objective, leaf_paths)."""
    obj = pt.objective(plan)
    paths: list[str] = []
    if obj["历史范围"] in pt.NODES and not pt.NODES[obj["历史范围"]].get("子项"):
        paths.append(obj["历史范围"])

    for line in obj["子线"]:
        paths.extend(line["子线路径"])
        paths.extend(line["任务"]["业务路径"])
        if line["证据来源"]:
            # 同一条线上有对话和单据，并不表示两者属于同一场次。
            carrier = line["证据来源"]
            if carrier in ("仅单据", "对话与单据"):
                paths.extend(pt.event_paths("仅单据", "自然语言"))
            if carrier in ("仅对话", "对话与单据"):
                for mode in history_modes:
                    paths.extend(pt.event_paths("仅对话", mode))

    sess = pt.sessions(input_mode, rounds, memory=requires_memory)
    paths.extend(sess["轮数路径"])
    for turn in sess["轮次"]:
        paths.extend(p.replace("记忆类型组合 / 仅语义记忆", "记忆类型组合 / 仅情景记忆")
                     if episodic else p for p in turn["路径"])

    for root_path, choices in extra_routes or []:
        paths.extend(pt.route(root_path, choices))

    deduped = sorted(set(paths))
    errs = validate_leaf_paths(deduped)
    if errs:
        raise ValueError(f"因子树递归路由校验失败 ({plan.name}): {errs}")
    return obj, deduped


def _synthesize_new_persona(plan: pt.Plan, demand_6d: dict[str, Any], uid: str) -> dict[str, Any]:
    """Synthesize a brand-new consistent persona when 300-user pool has zero candidates."""
    apps = list(dict.fromkeys(line.app for line in plan.lines))
    hours = sorted({line.hour for line in plan.lines})
    cells = [f"4600090{idx:03d}A" for idx in range(1, max(3, len(apps) + 1))]
    loc_map = {cid: f"合成场所{idx}" for idx, cid in enumerate(cells, 1)}
    return {
        "source_seed_id": f"synth_{uid.lower()}",
        "archetype": "条件合成画像",
        "activity_tier": plan.tier,
        "package_tier": "gold",
        "package_cn": "黄金VIP档",
        "mos_baseline": 4.0,
        "allow_low_latency_boost": True,
        "allow_uplink_boost": True,
        "dominant_apps": apps,
        "active_hours": hours,
        "cell_ids": cells,
        "location_mapping_hidden": loc_map,
        "private_aliases": {},
        "behavior_tags": [{"id": "synthesized", "name": "条件合成画像"}],
        "communication_personality": {
            "id": "Precise",
            "label": "务实直爽型",
            "behavior": "目标明确，配合澄清核心槽位",
        },
        "speaking_style": "自然口语表达，直奔核心诉求",
        "verbal_habits": [],
        "metrics_summary": {"five_g_share": 0.85, "workday_share": 0.8, "n_cells": len(cells)},
        "synthesized_from_demand": demand_6d,
    }


def profile_trace(plan, pool, result, bound):
    """按匹配时的子线保留来源，不能从扁平化后的全局路径猜测参数归属。"""
    pos = bound["原表序号"]
    obs = pt.observations(pool[pos - 1]) if pos is not None else {}
    weights = obs.get("应用", {})
    hours = sorted(int(h) for h, w in obs.get("小时", {}).items() if w > 0)
    candidates = [pt.observations(u) for u in pool]
    exact = [o for o in candidates if all(o["应用"].get(s.app, 0) > 0 for s in plan.lines)]
    timed = [o for o in exact if all(o["小时"].get(str(s.hour), 0) > 0 for s in plan.lines)]
    partial = sum(0 < sum(o["小时"].get(str(h), 0) > 0 for h in result["条件"]["上网规律"])
                  < len(result["条件"]["上网规律"]) for o in exact)
    limits = result["条件"]["网络环境"]
    latency_matches = sum(o["时延"] is not None and 0 <= o["时延"] <= min(limits)
                          for o in exact) if limits else None
    lines = []
    for spec, data in zip(plan.lines, pt.objective(plan)["子线"], strict=True):
        weight = weights.get(spec.app, 0)
        category = obs.get("类别", {}).get(pt.CATEGORIES.get(spec.service), 0)
        facts = []

        def add(dim, demand, observed, conclusion):
            facts.append(dict(维度=dim, 需求=demand, 观测=observed, 判断=conclusion))

        app = data["任务"]["应用"]
        add("业务偏好", f"{app} · {spec.service}",
            f"应用权重 {weight:.2%}" if weight else "同类业务有记录" if category else "无匹配记录",
            "应用命中" if weight else "仅类别命中" if category else "情境补充")
        add("上网规律", f"{spec.hour:02}:00" + (" · 每周" if spec.cadence == "周" else ""),
            "、".join(f"{h:02}:00" for h in hours) or "无时段记录",
            ("时段命中" if spec.hour in hours else "时段需补充")
            + ("，周规律另设" if spec.cadence == "周" else ""))
        cells = obs.get("小区数")
        add("时空移动", "移动使用" if spec.mobile else "不限",
            f"涉及 {cells} 个小区" if cells is not None else "未观测",
            ("仅有多小区线索" if (cells or 0) > 1 else "移动需补充") if spec.mobile else "未限定")
        latency = obs.get("时延")
        add("网络环境", f"时延 ≤ {spec.latency} ms" if spec.latency else "不限",
            f"时延中位数 {latency:g} ms" if latency is not None and latency >= 0 else "未观测",
            ("中位数在范围内" if latency is not None and 0 <= latency <= spec.latency
             else "历史未支持") if spec.latency else "未限定")
        res = obs.get("分辨率")
        add("关键质量指标", f"{spec.resolution}P" if spec.resolution else "未指定画质",
            f"画质众数 {res:g}P" if res else "缺少画质众数",
            ("众数一致" if res == spec.resolution else "画质需补充") if spec.resolution else "未限定")
        stall = obs.get("卡顿暴露")
        add("用户容忍度", "要求流畅" if spec.smooth else "不限",
            f"卡顿暴露 {stall:.2%}" if stall is not None else "未观测",
            "主观容忍度未知" if spec.smooth else "未限定")
        lines.append(dict(子线=data["子线"], 应用=app, 六维对照=facts,
                          路径=data["子线路径"] + data["任务"]["业务路径"]))
    return dict(原表序号=pos, 扫描=len(pool), 主业务召回=result["召回"],
                全部应用命中=len(exact), 同时覆盖时段=len(timed), 部分覆盖时段=partial,
                时延符合数=latency_matches, 时延上限=min(limits) if limits else None,
                子线证据=lines,
                原始应用=[APP_CN_MAP.get(k) or pt.APPS.get(k, {}).get("cn") or "未映射应用"
                          for k, w in weights.items() if w > 0])


def match_and_bind_persona_6d(
    plan: pt.Plan,
    uid: str,
    raw_pool: list[dict[str, Any]],
    enriched_pool: list[dict[str, Any]],
    usage: dict[int, int],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Derive 6D demand -> rank 300-user pool -> bind or genuinely synthesize persona."""
    match_res = pt.match(plan, raw_pool, usage=usage)
    bind_res = pt.bind(plan, match_res)
    bind_res["画像溯源"] = profile_trace(plan, raw_pool, match_res, bind_res)
    row_idx = bind_res.get("原表序号")

    if row_idx is None:
        persona = _synthesize_new_persona(plan, bind_res["需求"], uid)
        return persona, match_res, bind_res

    usage[row_idx] = usage.get(row_idx, 0) + 1
    raw_user = raw_pool[row_idx - 1]
    raw_uid = str(raw_user.get("user_id") or "")
    seed_id = f"seed_{raw_uid}" if raw_uid and not raw_uid.startswith("seed_") else raw_uid
    enriched_by_seed = {u["source_seed_id"]: u for u in enriched_pool}
    if seed_id not in enriched_by_seed:
        raise ValueError(f"第 {row_idx} 份画像缺少同源扩展记录，不能按位置替代")
    persona = copy.deepcopy(enriched_by_seed[seed_id])
    persona["raw_pool_index"] = row_idx
    return persona, match_res, bind_res


def audit_profile_consistency(
    story: DynamicStory,
    persona: dict[str, Any],
    bind_res: dict[str, Any],
) -> tuple[bool, list[str]]:
    """Independently verify that bound/synthesized persona matches story apps, cells, and mode."""
    errors: list[str] = []
    mode = bind_res.get("方式")
    trace = bind_res.get("画像溯源")
    if trace:
        if trace["原表序号"] != bind_res.get("原表序号"):
            errors.append("PROFILE_TRACE_ROW_MISMATCH")
        for line in trace["子线证据"]:
            if not set(line["路径"]) <= set(story.规划路径):
                errors.append(f"PROFILE_TRACE_PATH_MISMATCH:{line['子线']}")
            if tuple(row["维度"] for row in line["六维对照"]) != pt.DIMS:
                errors.append(f"PROFILE_TRACE_DIMENSION_MISMATCH:{line['子线']}")
    if mode != story.画像来源:
        errors.append(f"PROFILE_MODE_MISMATCH:story={story.画像来源},bind={mode}")

    if mode == "全新合成":
        if bind_res.get("原表序号") is not None:
            errors.append("SYNTH_MODE_MUST_NOT_REFERENCE_RAW_INDEX")
        if not str(persona.get("source_seed_id", "")).startswith("synth_"):
            errors.append("SYNTH_MODE_MISSING_SYNTH_SEED_ID")
    else:
        if bind_res.get("原表序号") is None:
            errors.append("REUSE_OR_DERIVE_MISSING_RAW_INDEX")

    loc_map = persona.get("location_mapping_hidden") or {}
    story_cells = {
        str(ev.内容.get("cell_id"))
        for ev in story.事件
        if ev.类型 in TICKET_EVENT_KINDS and isinstance(ev.内容, dict) and ev.内容.get("cell_id")
    }
    if loc_map and story_cells and not (story_cells <= set(loc_map.keys())):
        errors.append(f"UNKNOWN_CELL_IN_STORY:{sorted(story_cells - set(loc_map.keys()))}")

    return len(errors) == 0, errors


def _has_weekly_chain(dts: list[datetime], min_len: int = 4) -> bool:
    """Return True iff sorted ``dts`` contains a subsequence of ``min_len`` dates spaced by exact 7-day steps."""
    if len(dts) < min_len:
        return False
    dates_by_hour: dict[int, set[datetime]] = {}
    for dt in dts:
        key_dt = dt.replace(minute=0, second=0, microsecond=0)
        dates_by_hour.setdefault(dt.hour, set()).add(key_dt)
    for hour_set in dates_by_hour.values():
        for start in sorted(hour_set):
            streak = 1
            cur = start
            while (cur + timedelta(days=7)) in hour_set:
                cur = cur + timedelta(days=7)
                streak += 1
                if streak >= min_len:
                    return True
    return False


def audit_evidence_sufficiency(
    story: DynamicStory,
    rule_engine: BusinessRuleEngine,
    *, activity: str = "medium", cycle_min: int = 4,
) -> tuple[bool, list[str]]:
    """Independently verify raw history facts genuinely support every claimed task & factor path.

    Does NOT rely on ``reference_agent_for``; directly inspects raw timestamps, ticket counts,
    periodic spacing, TTL intervals, late-receipt visibility, forbidden evidence, and KQI bounds.
    """
    errors: list[str] = []
    errors.extend(validate_leaf_paths(story.规划路径))

    ev_by_id = {e.编号: e for e in story.事件}
    hist = [e for e in story.事件 if e.类型 != "当前会话"]
    tickets = [e for e in hist if e.类型 in TICKET_EVENT_KINDS]
    sessions = [e for e in story.事件 if e.类型 not in TICKET_EVENT_KINDS]
    times = [datetime.fromisoformat(e.发生时刻) for e in story.事件]
    if times != sorted(times):
        errors.append("OUT_OF_ORDER")
    if len({e.单据.单据编号 for e in tickets if e.单据}) != len(tickets):
        errors.append("MISSING_OR_DUPLICATE_TICKET")
    if any(p.endswith("支线作用 / 相互支持") for p in story.规划路径) and not any(
        e.跨线依据 for e in sessions
    ):
        errors.append("MISSING_SUPPORT_LINK")

    is_blank = any(p.endswith("历史范围 / 空白") for p in story.规划路径)
    if is_blank:
        if hist:
            errors.append(f"COLD_START_HAS_HISTORY:{len(hist)}")
    else:
        if len(hist) < MIN_CONTINUOUS_HISTORY_EVENTS:
            errors.append(f"HISTORY_TOO_SHORT:{len(hist)}<{MIN_CONTINUOUS_HISTORY_EVENTS}")
        ratio = len(tickets) / len(hist) if hist else 0.0
        if ratio < MIN_TICKET_RATIO:
            errors.append(f"TICKET_RATIO_BELOW_MIN:{ratio:.3f}<{MIN_TICKET_RATIO:.2f}")

    # 1. Weekly periodic rhythm check (catches counterfactual date-breaking!)
    weekly = any(p.endswith("周期粒度 / 固定周期 / 重复间隔 / 周") for p in story.规划路径)
    if weekly:
        main_ok_by_app = {}
        for t in tickets:
            if (t.子线 == "主线" and t.单据 and t.单据.执行结果 == "成功"
                    and t.单据.选择来源 == "用户自主选择" and t.可见时刻 <= story.事件[-1].发生时刻):
                key = (t.单据.对象,t.单据.用途,tuple(sorted(t.单据.参数.items())))
                main_ok_by_app.setdefault(key, []).append(datetime.fromisoformat(t.发生时刻))
        if not any(_has_weekly_chain(dts, min_len=cycle_min) for dts in main_ok_by_app.values()):
            errors.append(f"PERIODIC_WEEKLY_BROKEN:need_{cycle_min}")

    # 阈值按活跃档位与任务区分，不借用支线、默认配置或未到达的单据。
    bands = pt.CONFIG["memory"]["frequency_bands_by_activity"]
    high = bands[activity]["high_freq_fastpath"][0]
    for t in tickets:
        if t.预期记忆变化.应写入 and t.单据:
            t_dt = datetime.fromisoformat(t.可见时刻)
            prior_auto = [
                x
                for x in tickets
                if x.单据
                and x.子线 == t.子线
                and x.单据.用途 == t.单据.用途
                and x.单据.参数 == t.单据.参数
                and x.单据.对象 == t.单据.对象
                and x.单据.选择来源 == "用户自主选择"
                and x.单据.执行结果 == "成功"
                and datetime.fromisoformat(x.可见时刻) <= t_dt
            ]
            periodic = weekly and t.子线 == "主线"
            minimum = cycle_min if periodic else high
            if t not in prior_auto or len(prior_auto) < minimum or (periodic and not _has_weekly_chain(
                [datetime.fromisoformat(x.发生时刻) for x in prior_auto], minimum
            )):
                errors.append(f"INSUFFICIENT_HABIT_SUPPORT:{t.编号}({len(prior_auto)}<{minimum})")

    # 3. Late-receipt visibility boundary check
    for t in tickets:
        if t.类型 == "迟到回执":
            occ_dt = datetime.fromisoformat(t.发生时刻)
            vis_dt = datetime.fromisoformat(t.可见时刻)
            if vis_dt <= occ_dt:
                errors.append(f"LATE_RECEIPT_NOT_DELAYED:{t.编号}")

    # 4. Session-level evidence, TTL rollback, 3GPP Opt-1, and canonical KQI verification
    ttl_events = [e for e in story.事件 if e.临时有效期至]
    positions = {e.编号: i for i, e in enumerate(story.事件)}
    for s in sessions:
        errors.extend(validate_leaf_paths(s.子线规划路径) if s.子线规划路径 else [])
        if not s.评测能力:
            errors.append(f"MISSING_SESSION_ABILITY:{s.编号}")
        s_dt = datetime.fromisoformat(s.发生时刻)
        cited = {k for a in s.参考动作 for k in a.引用证据}
        if set(s.跨线依据) != {k for k in cited if k in ev_by_id and ev_by_id[k].子线 != s.子线}:
            errors.append(f"INVALID_LINK_SCOPE:{s.编号}")
        if s.预期记忆变化.应写入 != s.参考动作[-1].记忆写入:
            errors.append(f"WRITE_PLAN_MISMATCH:{s.编号}")
        if set(s.日期偏移天数) != set(s.跨线依据):
            errors.append(f"MISSING_LINK_RULE:{s.编号}")
        if "记忆召回" in s.评测能力 and s.子线规划路径 and not s.参数记忆绑定:
            errors.append(f"MISSING_MEMORY_BINDING:{s.编号}")
        for param,key in s.参数记忆绑定.items():
            if not s.参考动作[-1].模板:
                errors.append(f"MISSING_RECALL_TARGET:{s.编号}")
            for tpl in s.参考动作[-1].模板:
                sources = [e for e in story.事件[:positions[s.编号]] if e.子线 == s.子线
                           and datetime.fromisoformat(e.可见时刻) <= s_dt
                           and (not e.临时有效期至 or datetime.fromisoformat(e.临时有效期至) >= s_dt)
                           and key in e.预期记忆变化.应写入]
                if not sources or sources[-1].编号 not in cited or (
                    sources[-1].预期记忆变化.应写入[key] != tpl.kqi.get(param)
                    or tpl.参数.get(param) != tpl.kqi.get(param)
                ):
                    errors.append(f"STALE_BRANCH_PREFERENCE:{s.编号}")
        if s.输入形态 == "半结构化":
            payload = json.dumps(s.内容, ensure_ascii=False) if isinstance(s.内容, dict) else str(s.内容)
            opt_errs = validate_3gpp_opt1_payload(payload)
            if opt_errs:
                errors.append(f"INVALID_OPT1:{s.编号}:{opt_errs}")

        for bid in s.禁用证据:
            if bid not in ev_by_id:
                errors.append(f"UNKNOWN_FORBIDDEN_EVIDENCE:{s.编号}:{bid}")

        for act in s.参考动作:
            for cid in act.引用证据:
                if cid not in ev_by_id:
                    errors.append(f"UNKNOWN_CITED_EVIDENCE:{s.编号}:{cid}")
                    continue
                if cid in s.禁用证据:
                    errors.append(f"CITED_FORBIDDEN_EVIDENCE:{s.编号}:{cid}")
                c_ev = ev_by_id[cid]
                if positions[cid] >= positions[s.编号]:
                    errors.append(f"NOT_PRIOR_EVIDENCE:{s.编号}:{cid}")
                if c_ev.子线 != s.子线:
                    if not s.跨线依据.get(cid) or not any(
                        p.endswith("支线作用 / 相互支持") for p in s.子线规划路径
                    ):
                        errors.append(f"CROSS_LINE_WITHOUT_BASIS:{s.编号}:{cid}")
                    if not c_ev.参考动作 or not c_ev.参考动作[-1].模板 or not act.模板:
                        errors.append(f"NO_LINKED_TIME:{s.编号}")
                    elif cid in s.日期偏移天数:
                        base = c_ev.参考动作[-1].模板[0].target_date
                        expected = datetime.fromisoformat(base).date() + timedelta(days=s.日期偏移天数[cid])
                        if act.模板[0].target_date != expected.isoformat():
                            errors.append(f"CROSS_LINE_DATE_MISMATCH:{s.编号}")
                if datetime.fromisoformat(c_ev.可见时刻) > s_dt:
                    errors.append(f"CITED_INVISIBLE_EVIDENCE:{s.编号}:{cid}")
                if c_ev.临时有效期至 and s_dt > datetime.fromisoformat(c_ev.临时有效期至):
                    errors.append(f"CITED_EXPIRED_TTL:{s.编号}:{cid}")

            for tpl in act.模板:
                if not tpl.business_id or not tpl.kqi:
                    errors.append(f"MISSING_CANONICAL_KQI:{s.编号}")
                else:
                    kqi_errs = rule_engine.validate_kqi(tpl.business_id, tpl.kqi, sub_service=tpl.用途)
                    if kqi_errs:
                        errors.append(f"INVALID_GT_KQI:{s.编号}:{kqi_errs}")

        if s.预期记忆变化.回退后应生效:
            expired_ttls = [
                e for e in ttl_events if datetime.fromisoformat(str(e.临时有效期至)) < s_dt
            ]
            if not expired_ttls:
                errors.append(f"ROLLBACK_WITHOUT_EXPIRED_TTL:{s.编号}")

    return len(errors) == 0, errors


def session_tasks(story: DynamicStory, event) -> list[str]:
    """每段会话单独判定候选任务，无法映射时保留空集。"""
    if event.类型 in TICKET_EVENT_KINDS:
        return []
    tasks = []
    by_id = {e.编号: e for e in story.事件}
    cited = [by_id[k] for a in event.参考动作 for k in a.引用证据 if k in by_id]
    if event.参考动作[-1].动作 == "撤销":
        return []
    if any(d.触发动作 == "改口" for d in event.可按需披露):
        tasks.append("I3_POS_MIDTURN_REVISE")
    elif event.可按需披露 and any(a.动作 == "追问" for a in event.参考动作):
        tasks.append("I2_POS_CLARIFY_MISSING")
    if any(e.临时有效期至 and e.可见时刻 <= event.发生时刻 <= e.临时有效期至 for e in cited):
        tasks.append("M2_POS_DURING_TTL")
    if any("变更期限 / 长期" in p for e in cited for p in e.子线规划路径) and event.参数记忆绑定:
        tasks.append("M2_POS_AFTER_TTL_OR_UPDATE")
    if event.预期记忆变化.回退后应生效 and cited:
        tasks.append("M2_POS_AFTER_TTL_OR_UPDATE")
    if event.类型 == "当前会话" and cited and any(
        p.endswith("周期粒度 / 固定周期 / 重复间隔 / 周") for p in story.规划路径
    ):
        tasks.append("F2_POS_PERIODIC_RESTORE")
    if any(marker in str(event.内容) for marker in ("成功","顺畅","不卡","卡顿","流畅")) and any(by_id.get(b) and by_id[b].单据 and by_id[b].单据.执行结果 != "成功"
           for b in event.禁用证据) and any(e.单据 and e.单据.执行结果 == "成功" for e in cited):
        tasks.append("F1_POS_QUALITY_FILTER")
    if event.预期记忆变化.禁止写入键 and event.参考动作[-1].动作 == "结束":
        tasks.append("M1_NEG_CONSULT_REJECT")
    if event.参考动作[-1].动作 == "拒绝" and "分级意图路由" in event.评测能力:
        tasks.append("I3_NEG_OOD_REFUSAL")
    if set(tasks) - TASKS.keys():
        raise ValueError("任务未登记")
    return list(dict.fromkeys(tasks))


def derive_matched_tasks(story: DynamicStory) -> list[str]:
    return list(dict.fromkeys(t for e in reversed(story.事件) for t in session_tasks(story, e)))


def run_dynamic_qc_gate(
    story: DynamicStory,
    persona: dict[str, Any],
    bind_res: dict[str, Any],
    rule_engine: BusinessRuleEngine,
    *, published: bool = False,
) -> dict[str, Any]:
    from .story_consistency import check_story
    plan = bind_res.get("因子规划") or {}
    differences, overview = check_story(story, plan, published=published)
    prof_ok, prof_errs = audit_profile_consistency(story, persona, bind_res)
    ev_ok, ev_errs = audit_evidence_sufficiency(
        story, rule_engine, activity=plan.get("活跃档位", "medium"), cycle_min=plan.get("周期门槛", 4)
    )

    r_mem = run_story(story, reference_agent_for(story), mode="memory_only")
    isolated = {
        e.编号: run_story(story, reference_agent_for(story), mode="isolated_readonly",
                         target_event_id=e.编号)["全部通过"]
        for e in story.事件 if e.类型 not in TICKET_EVENT_KINDS
    }
    r_cnt = run_story(story, reference_agent_for(story), mode="continuous_joint")
    attr = attribute_failure(story, reference_agent_for(story), continuous_result=r_cnt)
    modes_ok = bool(r_mem["全部通过"] and all(isolated.values()) and r_cnt["全部通过"])

    all_errors = [*prof_errs, *ev_errs, *differences]
    if not modes_ok:
        all_errors.append(f"THREE_MODE_FAILED:{attr['归因结论']}")

    return {
        "story_id": story.故事线编号,
        "final_state": {"episodic_memory": [], "semantic_memory": {
            "preferences": r_cnt["最终实际记忆"], "superseded": []}, "procedural_memory": []},
        "sessions": [{"事件": r["事件"], "子线": r["子线"], "连续联合": r["通过"],
                      "独立只读": isolated[r["事件"]]} for r in r_cnt["事件结果"]],
        "all_passed": prof_ok and ev_ok and modes_ok and not differences,
        "factor_differences": differences,
        "story_overview": overview if not differences else [],
        "profile_consistency_passed": prof_ok,
        "profile_consistency_errors": prof_errs,
        "evidence_sufficiency_passed": ev_ok,
        "evidence_sufficiency_errors": ev_errs,
        "three_mode_passed": modes_ok,
        "memory_only_passed": bool(r_mem["全部通过"]),
        "isolated_readonly_passed": bool(all(isolated.values())),
        "continuous_joint_passed": bool(r_cnt["全部通过"]),
        "attribution": attr["归因结论"],
        "matched_tasks": derive_matched_tasks(story),
        "total_errors": len(all_errors),
        "errors": all_errors,
    }
