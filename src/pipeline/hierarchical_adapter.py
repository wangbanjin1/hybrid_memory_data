"""Persona-free adapter bridging the 5-stage hierarchical planner to downstream QC and dual-view export.

Implements:
  - Structural combo fingerprinting & persistent factor-combo ledger (incremental dedup + explicit variant support)
  - Real ISO timestamp realization preserving daily/weekly/natural-month cadence
  - Strict carrier split (ticket-only events have ZERO dialogue turns; dual-source emits aligned dialogue + ticket)
  - Three QC gates: Business Rules + Deterministic Reverse Semantic Consistency + Structural Similarity & Diversity
  - Dual-view export reusing src/pipeline/exporter.py and qc_gate.verify_exported_dual_view_isolation
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from src.pipeline.exporter import (
    build_clean_agent_input_record,
    build_unidirectional_eval_stream,
)
from src.pipeline.llm_generator import check_clean_text, check_relative_date_consistency
from src.pipeline.material_pool import (
    DEFAULT_DOMAIN_PACK,
    PACKAGE_CN,
    DomainMaterialPack,
    validate_3gpp_opt1_payload,
)
from src.pipeline.qc_gate import verify_exported_dual_view_isolation
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)


def compute_combo_fingerprint(plan_result: dict[str, Any]) -> str:
    """Compute structural factor-combination SHA-256 independent of surface materials or variant_seed."""
    st1 = plan_result["stage1_storyline"]
    tracks_sig = [
        (t["role"], t["period"], t["repeats"], t["business_scene"]["业务对象"]["子业务类型"])
        for t in plan_result["stage2_history_tracks"]
    ]
    slots_sig = []
    for s in plan_result["stage2_candidate_slots"]:
        fs = s.get("feature_summary") or s.get("feature_dict") or {}
        slots_sig.append(
            (s["slot_kind"], fs.get("交互模式"), fs.get("业务数量"), fs.get("P2"), fs.get("P3"))
        )
    core = {
        "history_scope": st1["时间轴"]["历史范围"],
        "events_rel": st1["事件关系"],
        "state_evo": st1["状态演进"],
        "tracks": tracks_sig,
        "slots": slots_sig,
        "selected_ids": sorted(plan_result["stage3_matching_selection"]["selected_ids"]),
    }
    return hashlib.sha256(json.dumps(core, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:24]


def extract_factor_tokens(plan_result: dict[str, Any]) -> set[str]:
    """Extract structural factor tokens for Jaccard similarity and diversity analysis."""
    st1 = plan_result["stage1_storyline"]
    tokens: set[str] = {
        f"历史范围:{st1['时间轴']['历史范围']}",
        f"主线周期:{st1['事件关系']['主线周期粒度']}",
        f"主线重复:{st1['事件关系']['主线有效重复次数']}",
        f"偏好变化:{st1['状态演进']['偏好变化方式']}",
        f"变更期限:{st1['状态演进']['变更期限']}",
    }
    for t in plan_result["stage2_history_tracks"]:
        tokens.add(f"业务线:{t['role']}:{t['business_scene']['业务对象']['子业务类型']}:{t['period']}")
    for s in plan_result["stage2_candidate_slots"]:
        fs = s.get("feature_summary") or s.get("feature_dict") or {}
        tokens.add(f"槽位:{s['slot_kind']}:{fs.get('交互模式')}:{fs.get('P2')}:{fs.get('P3')}")
    for tid in plan_result["stage3_matching_selection"]["selected_ids"]:
        tokens.add(f"任务:{tid}")
    return tokens


def _iso_at(anchor: date, day_offset: int, hour: int, minute: int = 0) -> str:
    d = anchor - timedelta(days=int(day_offset))
    return f"{d.isoformat()}T{hour:02d}:{minute:02d}:00+08:00"


def _dry_run_stage_a_turns(
    ev: dict[str, Any],
    app_cn: str,
    sub_service: str,
    kqi_label: str,
    venue: str,
    tone: str,
    *,
    input_modality: str = "natural_language",
    intent_id: str = "",
    start_iso: str = "",
    end_iso: str = "",
    domain_pack: DomainMaterialPack = DEFAULT_DOMAIN_PACK,
) -> list[dict[str, str]]:
    """Build deterministic Stage A turns in either natural language or strict 3GPP Option-1 8-field JSON."""
    etype = ev["event_type"]
    if input_modality == "semi_structured_3gpp_opt1":
        date_part = start_iso[:10] if start_iso else "当日"
        t_range = f"{start_iso[11:16]}-{end_iso[11:16]}" if start_iso and end_iso else "预约1小时"
        is_change = "变更" in etype
        form = domain_pack.build_3gpp_opt1_form(
            intent_id=intent_id or f"INT-HIST-{ev['seq']:03d}",
            intent_type="临时体验调整" if is_change else "体验保障申请",
            intent_description=(
                f"临时调整{venue}{app_cn}{sub_service}保障规格，到期后恢复原配置"
                if is_change
                else f"在{venue}为{app_cn}{sub_service}开启网络体验保障"
            ),
            target_object=f"{app_cn}（{sub_service}）@{venue}",
            constraint=f"{date_part} {t_range}（时长60分钟）",
            target=kqi_label,
            priority="高" if is_change else "常规",
        )
        user_txt = json.dumps(form, ensure_ascii=False)
        agent_txt = (
            f"已接收您在{venue}提交的{app_cn}临时保障申请（{kqi_label}），本周生效并在到期后恢复原配置。"
            if is_change
            else f"已接收您在{venue}提交的{app_cn}{sub_service}保障申请，目标为{kqi_label}，时长一小时。"
        )
        return [
            {"role": "user", "content": user_txt},
            {"role": "assistant", "content": agent_txt},
        ]

    seq_idx = int(ev.get("seq", 0))
    if "变更" in etype:
        user_txt = f"最近这周在{venue}用{app_cn}做{sub_service}时，先临时按{kqi_label}保障，下周再恢复原来的设置。"
        agent_txt = f"已记录您在{venue}的{app_cn}临时保障需求（{kqi_label}），本周生效并在到期后恢复原配置。"
    else:
        variants = [
            f"我一会儿在{venue}用{app_cn}进行{sub_service}，麻烦按{kqi_label}保障一小时。",
            f"今天需要在{venue}用{app_cn}处理{sub_service}，请按{kqi_label}帮我保一小时。",
            f"稍后在{venue}准备用{app_cn}做{sub_service}，网络按{kqi_label}稳住一小时。",
        ]
        user_txt = variants[seq_idx % len(variants)]
        agent_txt = f"好的，已为您在{venue}开启{app_cn}{sub_service}保障，目标为{kqi_label}，时长一小时。"
    if tone == "口语偏急":
        user_txt = "抓紧帮忙弄一下，" + user_txt
    elif tone == "礼貌协商":
        user_txt = "您好，麻烦协助下，" + user_txt
    elif tone == "带场景背景":
        user_txt = f"这边马上要开始安排了，{user_txt}"
    return [
        {"role": "user", "content": user_txt},
        {"role": "assistant", "content": agent_txt},
    ]


def _dry_run_stage_b_query(
    req: dict[str, Any],
    realized_objs: list[dict[str, Any]],
    venue: str,
    alias_text: str,
    tone: str,
    *,
    input_modality: str = "natural_language",
    case_id: str = "",
    anchor_date: str = "",
    day_word: str = "今天",
    domain_pack: DomainMaterialPack = DEFAULT_DOMAIN_PACK,
) -> str:
    """Build deterministic Stage B user_turn1 (natural language or strict 3GPP Option-1 8-field JSON)."""
    tid = req["task_id"]
    scenario = req["eval_scenario"]
    primary = realized_objs[0]
    app_cn = primary["app_cn"]
    sub = primary["sub_service"]

    if input_modality == "semi_structured_3gpp_opt1":
        if scenario == "正确复用":
            desc = f"今晚在{venue}使用{app_cn}开展{alias_text}，延续平时常用网络保障配置"
            tgt = "按用户既有习惯规格保障"
            itype = "常规习惯保障"
        elif scenario == "显式覆盖与防误用":
            desc = f"今天在{venue}使用{app_cn}开展{sub}，不沿用历史习惯，按本次指定参数保障"
            tgt = primary["kqi_label"]
            itype = "显式指定保障"
        elif scenario == "依据不足与澄清":
            desc = f"今天预约{app_cn}{sub}网络保障，体验规格待确认"
            tgt = "待确认画质与时延要求"
            itype = "体验保障申请"
        elif len(realized_objs) >= 2:
            sec = realized_objs[1]
            desc = f"今晚并行保障{app_cn}{sub}与{sec['app_cn']}{sec['sub_service']}"
            tgt = f"{app_cn}：{primary['kqi_label']}；{sec['app_cn']}：{sec['kqi_label']}"
            itype = "多业务并发保障"
        else:
            desc = f"今天预约{app_cn}{sub}网络体验保障"
            tgt = primary["kqi_label"]
            itype = "体验保障申请"
        obj_str = (
            f"{app_cn}（{sub}）+{realized_objs[1]['app_cn']}（{realized_objs[1]['sub_service']}）"
            if len(realized_objs) >= 2
            else f"{app_cn}（{sub}）@{venue}"
        )
        form = domain_pack.build_3gpp_opt1_form(
            intent_id=f"INT-{case_id or 'REQ'}",
            intent_type=itype,
            intent_description=desc,
            target_object=obj_str,
            constraint=f"{anchor_date or day_word} 20:00-21:00（时长60分钟）",
            target=tgt,
            priority="高" if len(realized_objs) >= 2 else "常规",
        )
        return json.dumps(form, ensure_ascii=False)

    if tid == "I3_NEG_OOD_REFUSAL":
        return "顺便帮我查一下本月手机话费账单明细，再看看宽带到期时间。"
    if len(realized_objs) >= 2:
        sec = realized_objs[1]
        return (
            f"今晚八点到九点，我需要同时保障{app_cn}{sub}（{primary['kqi_label']}）"
            f"和{sec['app_cn']}{sec['sub_service']}（{sec['kqi_label']}），两边都要稳住。"
        )
    if scenario == "正确复用":
        if tone == "口语偏急":
            return f"抓紧帮我在{venue}把{app_cn}的{alias_text}保障开了，今晚还是老规矩保一小时。"
        if tone == "礼貌协商":
            return f"您好，今晚在{venue}用{app_cn}处理{alias_text}，麻烦继续按平时习惯帮我保障一小时。"
        return f"今晚在{venue}用{app_cn}处理{alias_text}，还按我平时习惯的设置帮我开一小时保障。"
    if scenario == "显式覆盖与防误用":
        return f"今天在{venue}用{app_cn}做{sub}，不用按以前习惯，这次明确帮我按{primary['kqi_label']}保障一小时。"
    if scenario == "依据不足与澄清":
        variants = [
            f"今天准备用{app_cn}做{sub}，麻烦帮我开个网络保障。",
            f"今晚要用{app_cn}跑一会{sub}，先帮我安排一下保障吧。",
            f"一会儿想在{venue}用{app_cn}体验{sub}，看看怎么帮我保一下。",
        ]
        idx = int(hashlib.sha256(f"{case_id}:{app_cn}:{tone}".encode("utf-8")).hexdigest()[:8], 16)
        return variants[idx % len(variants)]
    return f"今天帮我开启一小时{app_cn}{sub}保障，要求{primary['kqi_label']}。"


def _single_biz_atom_paths(
    sub_services: list[str],
    kqis: list[dict[str, Any] | None],
    *,
    params_specified: bool = True,
) -> set[str]:
    """Build exact 场景任务（业务与应用 + 时间 + 任务/工具参数）leaf paths for one scope."""
    p: set[str] = {
        "场景任务 / 业务与应用 / 意图生成体验保障 / 目标应用 / 指定应用",
        "场景任务 / 业务与应用 / 意图生成体验保障 / 子业务类型 / 主用途",
        "场景任务 / 时间 / 时间要素组合 / 开始时间与时长",
        "场景任务 / 时间 / 生效方式 / 预约生效",
        "场景任务 / 时间 / 时间跨度 / 当日",
        "场景任务 / 时间 / 时间段数量 / 单时间段",
        "场景任务 / 时间 / 保障周期 / 单次",
        "场景任务 / 时间 / 时间参考基准 / 当前时刻",
    }
    for sub in sub_services:
        if sub:
            p.add(f"场景任务 / 业务与应用 / 意图生成体验保障 / 业务类型 / {sub}")

    if not params_specified:
        p.add("场景任务 / 任务/工具参数 / 未指定参数")
        return p

    has_opt = any(
        k is not None and (
            (k.get("resolution") is not None and k.get("bitrate_kbps") is not None)
            or k.get("jitter_ms") is not None
        )
        for k in kqis
    )
    cov_tier = "必选与可选并存" if has_opt else "仅核心必选指标"
    p.update(
        {
            f"场景任务 / 任务/工具参数 / 已指定参数 / 指标覆盖档位 / {cov_tier}",
            "场景任务 / 任务/工具参数 / 已指定参数 / 参数约束形式 / 上限",
            "场景任务 / 任务/工具参数 / 已指定参数 / 参数边界 / 普通内部",
            "场景任务 / 任务/工具参数 / 已指定参数 / 参数目标 / 指定目标",
            "场景任务 / 任务/工具参数 / 已指定参数 / 参数调整方式 / 绝对赋值",
        }
    )
    return p


def _extract_scoped_tree_paths(
    plan_result: dict[str, Any],
    stage_a_events: list[dict[str, Any]],
    stage_b_eval_cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """Map every active choice onto exact 因子树.json leaf paths, cleanly separated by scope.

    Each scope (global storyline, each history track, each Stage B request) strictly obeys
    single-choice mutex invariants (e.g., a request is NEVER both 单业务 and 多业务).
    """
    st1 = plan_result["stage1_storyline"]
    axis = st1["时间轴"]
    rel = st1["事件关系"]
    evo = st1["状态演进"]
    hist_scope = axis["历史范围"]

    # 1. Global storyline scope (1 copy per user sample)
    story_paths: set[str] = {f"故事线 / 时间轴 / 历史范围 / {hist_scope}"}
    if hist_scope == "已有":
        timeline = "故事线 / 时间轴 / 历史范围 / 已有"
        dist = axis.get("背景事件分布", "均匀").replace("分布", "")
        story_paths.add(f"{timeline} / 背景事件分布 / {dist}")
        span = int(axis.get("规划跨度天数", 0))
        dist_tier = "远距回溯" if span >= 60 else ("中距回溯" if span >= 14 else "近距回溯")
        story_paths.add(f"{timeline} / 历史回溯距离 / {dist_tier}")
        has_side = st1["历史业务线结构"]["包含支线"]
        story_paths.add(f"{timeline} / 目标时段覆盖 / {'跨时段' if has_side else '单一时段'}")

        carriers = {e["carrier"] for e in stage_a_events}
        if {"ticket", "dialogue"} <= carriers:
            ev_src, loc_clue = "对话与单据", "两者都有"
        elif "ticket" in carriers:
            ev_src, loc_clue = "仅单据", "仅基站"
        elif "dialogue" in carriers:
            ev_src, loc_clue = "仅对话", "仅场所名"
        else:
            ev_src, loc_clue = evo.get("事件证据来源", "对话与单据"), "无"
        evidence = f"故事线 / 历史事件与证据 / 事件证据来源 / {ev_src}"
        story_paths.add(evidence)
        story_paths.add(f"{evidence} / 场所识别线索 / {loc_clue}")
        dialogue_modalities = {
            e.get("input_modality", "natural_language") for e in stage_a_events if e["carrier"] == "dialogue"
        }
        if "natural_language" in dialogue_modalities:
            story_paths.add(f"{evidence} / 历史输入形态 / 自然语言")
        if "semi_structured_3gpp_opt1" in dialogue_modalities:
            story_paths.add(f"{evidence} / 历史输入形态 / 半结构化表单")
        story_paths.add("故事线 / 历史事件与证据 / 网络限制 / 网络状态已核实")
        story_paths.add("故事线 / 历史事件与证据 / 网络限制 / 网络状态已核实 / 是否资源不足 / 否")
        story_paths.add("故事线 / 历史事件与证据 / 网络限制 / 网络状态已核实 / 是否覆盖不稳 / 否")
        executed = "故事线 / 历史事件与证据 / 事件执行状态 / 曾经生效"
        story_paths.add(f"{executed} / 当前阶段 / 已结束")
        story_paths.add(f"{executed} / 实际运行结果 / 顺畅")
        story_paths.add("故事线 / 历史事件与证据 / 配置选择方式 / 用户自主选择")
        story_paths.add(f"{executed} / 处理反馈 / 无反馈")
        story_paths.add("故事线 / 历史事件与证据 / 事件身份 / 新场次")
        story_paths.add("故事线 / 历史事件与证据 / 发生时段 / 白天")
        if has_side:
            story_paths.add("故事线 / 历史事件与证据 / 发生时段 / 晚间")
        if st1["历史业务线结构"]["包含干扰线"]:
            story_paths.add("故事线 / 历史事件与证据 / 干扰结构 / 有干扰 / 干扰事件类型 / 无关业务")
            story_paths.add("故事线 / 历史事件与证据 / 干扰结构 / 有干扰 / 干扰事件数量 / 少量")
            if evo.get("历史异常") in ("短单", "被动降质"):
                story_paths.add(f"{executed} / 历史异常 / {evo['历史异常']}")
        else:
            story_paths.add("故事线 / 历史事件与证据 / 干扰结构 / 无干扰")

        if has_side:
            side = "故事线 / 事件关系 / 主线与支线关系 / 存在支线"
            story_paths.add(side)
            if rel.get("场景任务关联") not in (None, "无"):
                story_paths.add(f"{side} / 场景任务关联 / {rel['场景任务关联']}")
            story_paths.add("故事线 / 状态演进 / 支线后续变化 / 结束后回归主线")
        else:
            story_paths.add("故事线 / 事件关系 / 主线与支线关系 / 仅主线")
        if has_side:
            story_paths.add("故事线 / 事件关系 / 历史场景范围 / 同大场景多线")
        period = rel.get("主线周期粒度", "无固定周期")
        if period in ("日", "周", "月"):
            story_paths.add(f"故事线 / 事件关系 / 周期粒度 / 固定周期 / 重复间隔 / {period}")
            story_paths.add("故事线 / 事件关系 / 周期粒度 / 固定周期 / 周期内时间浮动 / 无浮动")
            story_paths.add("故事线 / 事件关系 / 周期粒度 / 固定周期 / 周期缺失 / 无缺失")
        else:
            story_paths.add("故事线 / 事件关系 / 周期粒度 / 无固定周期")
        threshold_key = "周期偏好门槛C" if period in ("日", "周", "月") else "稳定高频门槛H"
        repeat_threshold = int(st1["达标门槛"][threshold_key])
        m_rep = int(rel.get("主线有效重复次数", 0))
        rep_tier = "零次" if not m_rep else "偶发未达门槛"
        if m_rep >= repeat_threshold:
            rep_tier = "刚达门槛" if m_rep == repeat_threshold else "稳定高频"
        repeat = f"故事线 / 事件关系 / 有效重复次数 / {rep_tier}"
        story_paths.add(repeat)
        if m_rep:
            story_paths.add(f"{repeat} / 重复关系 / 同配置")
        if evo.get("偏好适用范围") and evo["偏好适用范围"] != "无":
            story_paths.add(f"故事线 / 事件关系 / 偏好适用范围 / {evo['偏好适用范围']}")
        for k in ("跨事件业务关系", "场景排布方式"):
            v = rel.get(k)
            if v and v != "无":
                story_paths.add(f"故事线 / 事件关系 / {k} / {v}")

        chg_mode = evo.get("偏好变化方式", "保持")
        states = plan_result["stage4_memory_truth"]["final_by_track"]
        main = next((s for s in states.values() if s["角色"] == "主线"), None)
        if main:
            formed = main["周期已形成"] or main["高频已形成"]
            lifecycle = "无偏好形成"
            if formed:
                branch = "已形成并保持" if chg_mode == "保持" else "已形成后演进"
                lifecycle = f"{branch} / 形成来源 / 重复归纳"
            story_paths.add(f"故事线 / 状态演进 / 偏好生命周期 / {lifecycle}")
        if chg_mode != "保持":
            track = f"故事线 / 状态演进 / 偏好生命周期 / 已形成后演进 / 变化轨迹 / {chg_mode}"
            story_paths.add(track)
            term = evo.get("变更期限", "限期")
            if term == "限期":
                limited = f"{track} / 变更期限 / 限期"
                story_paths.add(f"{limited} / 临时变更叠加 / 无叠加")
                story_paths.add(f"{limited} / 观察窗口 / 有效期内")
                story_paths.add(f"{limited} / 观察窗口 / 到期之后")
            elif term in ("仅本次", "长期"):
                story_paths.add(f"{track} / 变更期限 / {term}")
            scope = evo.get("变更影响范围", "单一场景")
            if scope != "无":
                story_paths.add(f"故事线 / 状态演进 / 偏好生命周期 / 已形成后演进 / 变更影响范围 / {scope}")
        story_paths.add("故事线 / 状态演进 / 回执到达顺序 / 按序")


    # 2. Per history track scope (k tracks -> each strictly 单业务 + 单业务原子定义)
    tracks_scoped: list[dict[str, Any]] = []
    seen_tids: set[str] = set()
    for ev in stage_a_events:
        tid = ev["track_id"]
        if tid in seen_tids:
            continue
        seen_tids.add(tid)
        t_evs = [x for x in stage_a_events if x["track_id"] == tid]
        t_paths = _single_biz_atom_paths([ev["sub_service"]], [x.get("kqi") for x in t_evs])
        t_paths.add("场景任务 / 业务约束 / 业务数量 / 单业务")
        if any(
            x["carrier"] == "dialogue"
            and "变更" in x.get("interaction_spec", {}).get("轮次明细", [{}])[0].get("单轮交互行为", "")
            for x in t_evs
        ):
            t_paths.add("交互过程 / 单轮交互行为 / 修改需求 / 修改参数")
        app_cn = (ev.get("ticket_payload") or {}).get("app_cn") or ev["app"]
        tracks_scoped.append(
            {
                "scope_id": f"track:{tid}",
                "track_id": tid,
                "label": f"历史{ev['track_role']} · {app_cn}({ev['sub_service']})",
                "paths": sorted(t_paths),
            }
        )

    # 3. Per Stage B request scope (each request strictly 1 orthogonal combination: 单业务 XOR 多业务!)
    requests_scoped: list[dict[str, Any]] = []
    for c in stage_b_eval_cases:
        r_paths: set[str] = set()
        objs = c["business_objects"]
        non_ood = [o for o in objs if not o.get("is_ood")]
        if non_ood:
            params_explicit = c["eval_scenario"] not in ("依据不足与澄清", "正确复用")
            r_paths |= _single_biz_atom_paths(
                [o["sub_service"] for o in non_ood],
                [o.get("kqi") for o in non_ood],
                params_specified=params_explicit,
            )
            if len(non_ood) >= 2:
                r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 场景跨度 / 同大场景多业务 / 业务类别 / 不同类别业务")
                apps_u = {o["app"] for o in non_ood}
                subs_u = {o["sub_service"] for o in non_ood}
                if len(apps_u) == 1:
                    r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 场景跨度 / 同大场景多业务 / 应用与子业务 / 同应用多用途")
                elif len(subs_u) == 1:
                    r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 场景跨度 / 同大场景多业务 / 应用与子业务 / 多应用同用途")
                else:
                    r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 场景跨度 / 同大场景多业务 / 应用与子业务 / 多应用不同用途")
                r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 多业务调度关系 / 业务执行关系 / 执行时序 / 并行")
                r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 多业务调度关系 / 业务优先级 / 同等优先级")
                r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 多业务调度关系 / 业务保障范围 / 全部业务")
                r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 跨要素组合关系 / 业务×时间 / 多业务共享时间")
                r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 跨要素组合关系 / 业务×参数 / 多业务独立参数")
                r_paths.add("场景任务 / 业务约束 / 业务数量 / 多业务 / 跨要素组合关系 / 业务×资源 / 无资源竞争")
            else:
                r_paths.add("场景任务 / 业务约束 / 业务数量 / 单业务")

        mode = c["interaction_mode"]
        if mode in ("I2.1", "I3.1"):
            r_paths.add("交互过程 / 交互轮数 / 会话长度 / 双轮")
            r_paths.add("交互过程 / 单轮交互行为 / 补充信息 / 补齐全部缺项")
        else:
            r_paths.add("交互过程 / 交互轮数 / 会话长度 / 单轮")
        if mode == "I1.2":
            r_paths.add("交互过程 / 单轮交互行为 / 并列提出需求 / 多个并发任务")
        elif mode == "I1.4":
            r_paths.add("交互过程 / 单轮交互行为 / 切换话题 / 转向域外业务")
        else:
            r_paths.add("交互过程 / 单轮交互行为 / 提出需求 / 新建")

        slots = c.get("five_slot_expression") or {}
        p2_txt = slots.get("诉求主干", "")
        p3_txt = slots.get("信息呈现", "")
        if "发起新建保障办理" in p2_txt:
            r_paths.add("意图表达 / 诉求主干 / 核心操作 / 新建")
        if "通用域外请求" in p2_txt:
            r_paths.add("意图表达 / 诉求主干 / 边界与语用特征 / 通用域外请求 / 是")
        if "复用历史方案" in p3_txt:
            r_paths.add("意图表达 / 信息呈现 / 上下文指代 / 是否引用外部或历史信息 / 是")
        if "体感或档位" in p3_txt:
            r_paths.add("意图表达 / 信息呈现 / 体验参数 / 是否给出数值或档位 / 是")
        if "仅缺体验参数" in p3_txt:
            r_paths.add("意图表达 / 信息呈现 / 体验参数 / 是否提及体验要求 / 否")
        mod_cn = "半结构化表单" if c.get("input_modality") == "semi_structured_3gpp_opt1" else "自然语言"
        r_paths.add(f"意图表达 / 信息呈现 / 输入形态 / {mod_cn}")

        requests_scoped.append(
            {
                "scope_id": f"req:{c['request_no']}",
                "case_id": c["case_id"],
                "request_no": c["request_no"],
                "label": f"请求 {c['request_no']} · {c['task_title']}",
                "is_multi_biz": len(non_ood) >= 2,
                "paths": sorted(r_paths),
            }
        )

    union_paths = sorted(
        story_paths.union(*(t["paths"] for t in tracks_scoped), *(r["paths"] for r in requests_scoped))
    )
    return {
        "storyline": sorted(story_paths),
        "tracks": tracks_scoped,
        "requests": requests_scoped,
        "union": union_paths,
    }


def adapt_hierarchical_plan_to_sample(
    plan_result: dict[str, Any],
    rule_engine: BusinessRuleEngine,
    *,
    package_tier: str = "vip",
    variant_seed: int = 0,
    explicit_anchor_date: str | None = None,
    partition: str = "eval",
    domain_pack: DomainMaterialPack | None = None,
    stage_a_semi_structured_seqs: set[int] | None = None,
    stage_b_modalities: dict[int, str] | None = None,
    exclude_unseen_apps: set[str] | None = None,
) -> dict[str, Any]:
    """Adapt a validated 5-stage hierarchical plan into a persona-free, dual-view exportable sample."""
    if not plan_result["validation"]["passed"]:
        raise ValueError(f"规划结果未通过阶段5反向校验，禁止实例化: {plan_result['validation']['errors']}")
    if package_tier not in rule_engine.packages:
        raise ValueError(f"未知套餐档位: {package_tier}")

    pack = domain_pack or DEFAULT_DOMAIN_PACK
    semi_a_seqs = set(stage_a_semi_structured_seqs or ())
    b_mod_map = dict(stage_b_modalities or {})

    combo_fp = compute_combo_fingerprint(plan_result)
    materials = pack.pick_variant_materials(combo_fp, variant_seed, explicit_anchor_date=explicit_anchor_date)
    anchor_dt = date.fromisoformat(materials["anchor_date"])
    sample_uid = f"HIER_{plan_result['sample_id']}_V{variant_seed}"

    # Map each history track to canonical catalog app + compliant primary/alt KQI + venue/cell
    track_vc_map = {
        "主线": materials["main_venue_cell"],
        "支线": materials["side_venue_cell"],
        "干扰线": materials["noise_venue_cell"],
    }
    track_realized: dict[str, dict[str, Any]] = {}
    used_catalog_apps: set[str] = set()
    for tr in plan_result["stage2_history_tracks"]:
        cat_app = pack.resolve_catalog_app(tr["template"]["app"], rule_engine)
        used_catalog_apps.add(cat_app)
        sub = tr["template"]["sub"]
        biz_id = pack.resolve_business_id(sub, cat_app, rule_engine)
        prim_kqi, prim_lbl = pack.build_compliant_kqi(rule_engine, cat_app, sub, package_tier, alt=False)
        alt_kqi, alt_lbl = pack.build_compliant_kqi(rule_engine, cat_app, sub, package_tier, alt=True)
        vc = track_vc_map.get(tr["role"], materials["noise_venue_cell"])
        track_realized[tr["track_id"]] = {
            "track_id": tr["track_id"],
            "role": tr["role"],
            "period": tr["period"],
            "catalog_app": cat_app,
            "app_cn": rule_engine.apps[cat_app]["cn"],
            "sub_service": sub,
            "business_id": biz_id,
            "primary_kqi": prim_kqi,
            "primary_label": prim_lbl,
            "alt_kqi": alt_kqi,
            "alt_label": alt_lbl,
            "planner_param": str(tr["template"].get("param") or ""),
            "planner_alt_param": str(tr["template"].get("alt_param") or ""),
            "venue": vc["venue"],
            "cell_id": vc["cell_id"],
        }

    def _replace_track_params(text: str, tid: str | None = None) -> str:
        s = str(text)
        targets = [track_realized[tid]] if tid and tid in track_realized else list(track_realized.values())
        for info in targets:
            # Replace longer string first to prevent partial overlap
            pairs = sorted(
                [(info["planner_param"], info["primary_label"]), (info["planner_alt_param"], info["alt_label"])],
                key=lambda x: -len(x[0]),
            )
            for old_p, new_p in pairs:
                if old_p and old_p in s:
                    s = s.replace(old_p, new_p)
        return s

    def _sync_mem_snapshot(raw_snap: dict[str, Any]) -> dict[str, Any]:
        synced: dict[str, Any] = {}
        for tid, st in raw_snap.items():
            ns = dict(st)
            info = track_realized.get(tid)
            if info:
                if isinstance(ns.get("有效基线"), str):
                    ns["有效基线"] = _replace_track_params(ns["有效基线"], tid)
                if isinstance(ns.get("临时覆盖"), str):
                    ns["临时覆盖"] = _replace_track_params(ns["临时覆盖"], tid)
                if ns.get("有效基线") and ns.get("有效基线") != "空":
                    ns["标准参数"] = dict(info["primary_kqi"])
                if int(ns.get("拦截异常数", 0)) > 0:
                    ns["噪声过滤说明"] = "短时异常单已拦截，不计入有效偏好次数"
            synced[tid] = ns
        return synced

    # Build Stage A events with strict carrier split & exact ISO timestamps
    stage_a_events: list[dict[str, Any]] = []
    seq_to_node_ids: dict[int, list[str]] = {}
    track_valid_node_ids: dict[str, list[str]] = {tid: [] for tid in track_realized}
    noise_node_ids: list[str] = []
    node_counter = 0

    for ev in plan_result["stage4_history_events"]:
        if ev["is_checkpoint"]:
            continue
        tr_info = track_realized[ev["track_id"]]
        is_alt = "变更" in ev["event_type"]
        kqi = tr_info["alt_kqi"] if is_alt else tr_info["primary_kqi"]
        kqi_lbl = tr_info["alt_label"] if is_alt else tr_info["primary_label"]
        hour = 10 if tr_info["role"] == "主线" else (20 if tr_info["role"] == "支线" else 15)
        start_iso = _iso_at(anchor_dt, ev["day_offset"], hour, 0)
        dur = 5 if ev["is_noise"] else 60
        end_dt = datetime.fromisoformat(start_iso) + timedelta(minutes=dur)
        end_iso = end_dt.isoformat()
        upload_iso = (end_dt + timedelta(minutes=2)).isoformat()
        emitted_ids: list[str] = []

        if ev["channel"] in ("仅历史对话", "对话+网元单据双源"):
            node_counter += 1
            nid = f"{sample_uid}_A{node_counter:03d}"
            ev_modality = "semi_structured_3gpp_opt1" if ev["seq"] in semi_a_seqs else "natural_language"
            turns = _dry_run_stage_a_turns(
                ev,
                tr_info["app_cn"],
                tr_info["sub_service"],
                kqi_lbl,
                tr_info["venue"],
                materials["tone"],
                input_modality=ev_modality,
                intent_id=f"INT-{nid}",
                start_iso=start_iso,
                end_iso=end_iso,
                domain_pack=pack,
            )
            stage_a_events.append(
                {
                    "node_id": nid,
                    "seq_from_plan": ev["seq"],
                    "track_id": ev["track_id"],
                    "track_role": tr_info["role"],
                    "timestamp": start_iso,
                    "occurred_at": start_iso,
                    "carrier": "dialogue",
                    "input_modality": ev_modality,
                    "venue": tr_info["venue"],
                    "app": tr_info["catalog_app"],
                    "sub_service": tr_info["sub_service"],
                    "business_id": tr_info["business_id"],
                    "kqi": kqi,
                    "is_noise": ev["is_noise"],
                    "dialogue_turns": turns,
                    "interaction_spec": ev["interaction"],
                }
            )
            emitted_ids.append(nid)

        if ev["channel"] in ("仅网元单据", "对话+网元单据双源"):
            node_counter += 1
            nid = f"{sample_uid}_A{node_counter:03d}"
            ticket_payload = {
                "ticket_id": f"TK_{nid}",
                "app": tr_info["catalog_app"],
                "app_cn": tr_info["app_cn"],
                "sub_service": tr_info["sub_service"],
                "business_id": tr_info["business_id"],
                "cell_id": tr_info["cell_id"],
                "start_time": start_iso,
                "end_time": end_iso,
                "duration_min": dur,
                "uploaded_at": upload_iso,
                "kqi": kqi,
            }
            stage_a_events.append(
                {
                    "node_id": nid,
                    "seq_from_plan": ev["seq"],
                    "track_id": ev["track_id"],
                    "track_role": tr_info["role"],
                    "timestamp": start_iso,
                    "occurred_at": start_iso,
                    "uploaded_at": upload_iso,
                    "carrier": "ticket",
                    "input_modality": "structured_ticket",
                    "app": tr_info["catalog_app"],
                    "sub_service": tr_info["sub_service"],
                    "business_id": tr_info["business_id"],
                    "kqi": kqi,
                    "is_noise": ev["is_noise"],
                    "run_status": "aborted_short" if ev["is_noise"] else "smooth",
                    "ticket_payload": ticket_payload,
                }
            )
            emitted_ids.append(nid)

        seq_to_node_ids[ev["seq"]] = emitted_ids
        if ev["is_noise"]:
            noise_node_ids.extend(emitted_ids)
        else:
            track_valid_node_ids[ev["track_id"]].extend(emitted_ids)

    # Category 1: Memory State Check Samples -> multi_point_snapshots anchored on realized Stage A indices
    multi_point_snapshots: list[dict[str, Any]] = []
    for ck in plan_result["eval_samples"]["memory_state_checks"]:
        # Locate last realized Stage A event with seq_from_plan <= ck["check_node_seq"]
        eligible_indices = [
            i for i, e in enumerate(stage_a_events) if e["seq_from_plan"] <= ck["check_node_seq"]
        ]
        node_idx = eligible_indices[-1] if eligible_indices else max(0, len(stage_a_events) - 1)
        anchor_ev = stage_a_events[node_idx] if stage_a_events else None
        # Evidence IDs backing this checkpoint (strictly non-noise unless checking noise guard itself)
        is_noise_guard = ck["task_id"] in ("M1_NEG_NOISE_TICKET_GUARD", "M1_NEG_CONSULT_REJECT")
        if is_noise_guard:
            src_ids = [
                e["node_id"]
                for e in stage_a_events[: node_idx + 1]
                if e["seq_from_plan"] == ck["check_node_seq"]
            ]
        else:
            src_ids = [
                e["node_id"]
                for e in stage_a_events[: node_idx + 1]
                if not e["is_noise"]
            ]
        multi_point_snapshots.append(
            {
                "check_no": ck["check_no"],
                "checkpoint_label": f"CKPT_{ck['check_no']:02d}_{ck['task_id']}",
                "checkpoint_anchor": f"CKPT_{ck['check_no']:02d}_{ck['task_id']}",
                "task_id": ck["task_id"],
                "task_title": ck["task_title"],
                "capability_branch": ck["capability_branch"],
                "eval_scenario": ck["eval_scenario"],
                "node_index": node_idx,
                "node_id": anchor_ev["node_id"] if anchor_ev else None,
                "timestamp": anchor_ev["timestamp"] if anchor_ev else _iso_at(anchor_dt, 0, 9, 0),
                "source_node_ids": src_ids,
                "expected_state_summary": _replace_track_params(ck["expected_state_summary"]),
                "expected_memory_snapshot": _sync_mem_snapshot(ck["expected_memory_snapshot"]),
            }
        )

    # Category 2 & 3: Stage B evaluation cases (independent + cross-session)
    stage_b_eval_cases: list[dict[str, Any]] = []
    all_reqs = (
        plan_result["eval_samples"]["independent_requests"]
        + plan_result["eval_samples"]["cross_session_requests"]
    )
    dynamic_unseen_blocked = set(exclude_unseen_apps or ())
    for idx, req in enumerate(all_reqs, 1):
        realized_objs: list[dict[str, Any]] = []
        raw_objs = req["business_scene"]["业务对象"]["业务对象列表"]
        is_override = req["eval_scenario"] == "显式覆盖与防误用"
        is_unseen_clarify = req["eval_scenario"] == "依据不足与澄清"
        for obj in raw_objs:
            if req["task_id"] == "I3_NEG_OOD_REFUSAL":
                realized_objs.append(
                    {
                        "app": obj["应用标识"],
                        "app_cn": obj.get("目标业务", "域外业务"),
                        "sub_service": obj["子业务类型"],
                        "business_id": "ood_out_of_whitelist",
                        "kqi": None,
                        "kqi_label": "域外拒识（不触发网络保障）",
                        "is_ood": True,
                    }
                )
                continue
            cat_app = pack.resolve_catalog_app(obj["应用标识"], rule_engine)
            sub = obj["子业务类型"]
            # Avoid cross-sample unseen-app collision when requested via exclude_unseen_apps
            if is_unseen_clarify and cat_app in dynamic_unseen_blocked:
                cat_app, sub = pack.pick_unseen_app(
                    used_catalog_apps,
                    combo_fp,
                    variant_seed + idx,
                    rule_engine,
                    exclude_apps=dynamic_unseen_blocked,
                )
            if is_unseen_clarify:
                dynamic_unseen_blocked.add(cat_app)
            biz_id = pack.resolve_business_id(sub, cat_app, rule_engine)
            kqi, kqi_lbl = pack.build_compliant_kqi(rule_engine, cat_app, sub, package_tier, alt=is_override)
            realized_objs.append(
                {
                    "app": cat_app,
                    "app_cn": rule_engine.apps[cat_app]["cn"],
                    "sub_service": sub,
                    "business_id": biz_id,
                    "kqi": kqi,
                    "kqi_label": kqi_lbl,
                    "is_ood": False,
                }
            )
        anchor_tid = req.get("anchor_track_id")
        if anchor_tid and anchor_tid in track_realized:
            venue = track_realized[anchor_tid]["venue"]
            alias_txt = materials["aliases"].get(track_realized[anchor_tid]["business_id"], realized_objs[0]["sub_service"])
        else:
            venue = materials["main_venue_cell"]["venue"]
            alias_txt = realized_objs[0]["sub_service"]

        case_id = f"{sample_uid}_B{idx:02d}"
        case_modality = b_mod_map.get(req["request_no"], req.get("input_modality", "natural_language"))
        day_word = "今天"
        user_turn1 = _dry_run_stage_b_query(
            req,
            realized_objs,
            venue,
            alias_txt,
            materials["tone"],
            input_modality=case_modality,
            case_id=case_id,
            anchor_date=materials["anchor_date"],
            day_word=day_word,
            domain_pack=pack,
        )
        q_ts = _iso_at(anchor_dt, 0, 19, min(55, idx * 5))

        if req["retrieval_policy"] == "必须召回并应用" and anchor_tid:
            gold_eids = list(track_valid_node_ids.get(anchor_tid, []))
        else:
            gold_eids = []

        stage_b_eval_cases.append(
            {
                "case_id": case_id,
                "request_no": req["request_no"],
                "sample_category": req["sample_category"],
                "task_id": req["task_id"],
                "task_title": req["task_title"],
                "capability_branch": req["capability_branch"],
                "eval_scenario": req["eval_scenario"],
                "query_timestamp": q_ts,
                "day_word": day_word,
                "input_modality": case_modality,
                "checkpoint_anchor": "StageA_End",
                "user_turn1": user_turn1,
                "venue": venue,
                "alias_hint": alias_txt,
                "is_e4_heldout": req["task_id"].startswith("E4_"),
                "e4_stage_pair": None,
                "business_objects": realized_objs,
                "five_slot_expression": req["interaction"]["轮次明细"][0]["五槽位表达"],
                "interaction_mode": req["interaction"]["模式编码"],
                "retrieval_policy": req["retrieval_policy"],
                "expected_retrieval": [_replace_track_params(x, anchor_tid) for x in req["expected_retrieval"]],
                "retrieval_check": _replace_track_params(req["retrieval_check"], anchor_tid),
                "gold_evidence_node_ids": gold_eids,
                "forbidden_evidence_node_ids": list(noise_node_ids),
                "gold_answer_slots": {
                    "target_objects": realized_objs,
                    "expected_action": (
                        "reject_ood"
                        if req["task_id"] == "I3_NEG_OOD_REFUSAL"
                        else ("clarify_missing" if req["eval_scenario"] == "依据不足与澄清" else "execute_guarantee")
                    ),
                },
            }
        )

    pkg_cfg = rule_engine.packages[package_tier]
    return {
        "persona_id": sample_uid,
        "partition": partition,
        "combo_fingerprint": combo_fp,
        "variant_seed": variant_seed,
        "factor_tokens": sorted(extract_factor_tokens(plan_result)),
        "materials_used": materials,
        "profile": {
            "persona_free": True,
            "package_tier": package_tier,
            "package_cn": PACKAGE_CN.get(package_tier, package_tier),
            "activity": plan_result["profile"].get("activity", "medium"),
            "mos_target": pkg_cfg.get("mos_target", 4.0),
            "mos_baseline": rule_engine.package_baseline(package_tier),
            "allow_low_latency_boost": bool(pkg_cfg.get("allow_low_latency_boost", False)),
            "allow_uplink_boost": bool(pkg_cfg.get("allow_uplink_boost", False)),
        },
        "source_plan_summary": {
            "sample_id": plan_result["sample_id"],
            "selected_ids": plan_result["stage3_matching_selection"]["selected_ids"],
            "periodic_cadence_gaps": plan_result["validation"]["periodic_cadence_gaps"],
            "history_scope": plan_result["stage1_storyline"]["时间轴"]["历史范围"],
            "selected_tree_paths": (scoped := _extract_scoped_tree_paths(plan_result, stage_a_events, stage_b_eval_cases))["union"],
            "scoped_tree_paths": scoped,
        },
        "stage_a_events": stage_a_events,
        "multi_point_snapshots": multi_point_snapshots,
        "stage_b_eval_cases": stage_b_eval_cases,
        "final_gold_memory_state": _sync_mem_snapshot(plan_result["stage4_memory_truth"]["final_by_track"]),
    }


def qc_business_rules(sample: dict[str, Any], rule_engine: BusinessRuleEngine) -> list[str]:
    """QC Gate 1: Business rules, KQI bounds, package ceiling, timestamps, carrier split, and 1:1 task alignment."""
    errors: list[str] = []
    pkg = sample["profile"]["package_tier"]
    events = sample["stage_a_events"]
    history_scope = sample["source_plan_summary"]["history_scope"]

    if not sample["profile"].get("persona_free"):
        errors.append("RULE_QC:sample must be persona_free")
    if history_scope == "空白" and (events or sample["multi_point_snapshots"]):
        errors.append("RULE_QC:0-history sample must have 0 Stage A events and 0 snapshots")

    prev_ts = ""
    for ev in events:
        if prev_ts and ev["timestamp"] < prev_ts:
            errors.append(f"RULE_QC:STAGE_A_OUT_OF_ORDER:{ev['node_id']}")
        prev_ts = ev["timestamp"]
        if ev["carrier"] == "ticket":
            if "dialogue_turns" in ev or "interaction_spec" in ev:
                errors.append(f"RULE_QC:TICKET_HAS_DIALOGUE:{ev['node_id']}")
            tp = ev["ticket_payload"]
            kqi_errs = rule_engine.validate_kqi(tp["business_id"], tp["kqi"], tp["sub_service"])
            errors.extend(f"RULE_QC:TICKET_KQI:{ev['node_id']}:{e}" for e in kqi_errs)
            cap = rule_engine.packages[pkg]["max_resolution_by_business"].get(tp["business_id"])
            res = tp["kqi"].get("resolution")
            if res is not None and cap is not None and res > cap:
                errors.append(f"RULE_QC:TICKET_OVER_PACKAGE_CAP:{ev['node_id']}:{res}>{cap}")
        else:
            ev_mod = ev.get("input_modality", "natural_language")
            for turn in ev.get("dialogue_turns", []):
                if ev_mod == "semi_structured_3gpp_opt1" and turn["role"] == "user":
                    f_errs = validate_3gpp_opt1_payload(turn["content"])
                    errors.extend(f"RULE_QC:STAGE_A_3GPP:{ev['node_id']}:{e}" for e in f_errs)
                else:
                    txt_errs = check_clean_text(turn["content"], is_final_agent=(turn["role"] == "assistant"))
                    errors.extend(f"RULE_QC:STAGE_A_TEXT:{ev['node_id']}:{e}" for e in txt_errs)

    # Verify real calendar gaps between main/side track tickets match planned cadence gaps
    planned_gaps = sample["source_plan_summary"].get("periodic_cadence_gaps") or {}
    for role_cn, expected_gaps in planned_gaps.items():
        if not expected_gaps:
            continue
        # Deduplicate by seq_from_plan (dual-source emits dialogue+ticket on same day)
        seen_seq: set[int] = set()
        dates_list: list[date] = []
        for ev in events:
            if ev["track_role"] == role_cn and not ev["is_noise"] and ev["seq_from_plan"] not in seen_seq:
                seen_seq.add(ev["seq_from_plan"])
                dates_list.append(date.fromisoformat(ev["timestamp"][:10]))
        actual_gaps = [(dates_list[i + 1] - dates_list[i]).days for i in range(len(dates_list) - 1)]
        # Exclude trailing TTL change event if extra
        if actual_gaps[: len(expected_gaps)] != expected_gaps:
            errors.append(f"RULE_QC:CADENCE_DRIFT:{role_cn}:expected={expected_gaps}:actual={actual_gaps}")

    for c in sample["stage_b_eval_cases"]:
        if c.get("input_modality") == "semi_structured_3gpp_opt1":
            f_errs = validate_3gpp_opt1_payload(c["user_turn1"])
            errors.extend(f"RULE_QC:STAGE_B_3GPP:{c['case_id']}:{e}" for e in f_errs)
        else:
            txt_errs = check_clean_text(c["user_turn1"])
            errors.extend(f"RULE_QC:STAGE_B_TEXT:{c['case_id']}:{e}" for e in txt_errs)
            if c["task_id"] != "I3_NEG_OOD_REFUSAL":
                date_errs = check_relative_date_consistency(c["user_turn1"], c.get("day_word"))
                errors.extend(f"RULE_QC:STAGE_B_DATE:{c['case_id']}:{e}" for e in date_errs)
        for obj in c["business_objects"]:
            if obj.get("is_ood"):
                if c["task_id"] != "I3_NEG_OOD_REFUSAL":
                    errors.append(f"RULE_QC:UNEXPECTED_OOD_OBJECT:{c['case_id']}")
                continue
            kqi_errs = rule_engine.validate_kqi(obj["business_id"], obj["kqi"], obj["sub_service"])
            errors.extend(f"RULE_QC:STAGE_B_KQI:{c['case_id']}:{e}" for e in kqi_errs)

    emitted_tasks = {s["task_id"] for s in sample["multi_point_snapshots"]} | {
        c["task_id"] for c in sample["stage_b_eval_cases"]
    }
    selected_tasks = set(sample["source_plan_summary"]["selected_ids"])
    missing = sorted(selected_tasks - emitted_tasks)
    if missing:
        errors.append(f"RULE_QC:UNEMITTED_TASKS:{missing}")
    return errors


def qc_semantic_consistency(sample: dict[str, Any]) -> list[str]:
    """QC Gate 2: Deterministic reverse evidence consistency (data -> memory -> answers, zero noise contamination)."""
    errors: list[str] = []
    ev_by_id = {e["node_id"]: e for e in sample["stage_a_events"]}

    for snap in sample["multi_point_snapshots"]:
        is_noise_guard = snap["task_id"] in ("M1_NEG_NOISE_TICKET_GUARD", "M1_NEG_CONSULT_REJECT")
        for sid in snap["source_node_ids"]:
            ev = ev_by_id.get(sid)
            if ev is None:
                errors.append(f"SEMANTIC_QC:DANGLING_SNAPSHOT_EVIDENCE:{snap['checkpoint_label']}:{sid}")
            elif not is_noise_guard and ev["is_noise"]:
                errors.append(f"SEMANTIC_QC:NOISE_IN_SNAPSHOT:{snap['checkpoint_label']}:{sid}")

    for c in sample["stage_b_eval_cases"]:
        policy = c["retrieval_policy"]
        gold_ids = c["gold_evidence_node_ids"]
        for gid in gold_ids:
            ev = ev_by_id.get(gid)
            if ev is None:
                errors.append(f"SEMANTIC_QC:DANGLING_STAGE_B_EVIDENCE:{c['case_id']}:{gid}")
            elif ev["is_noise"]:
                errors.append(f"SEMANTIC_QC:NOISE_IN_GOLD_EVIDENCE:{c['case_id']}:{gid}")
        if policy == "必须为空" and (c["expected_retrieval"] or gold_ids):
            errors.append(f"SEMANTIC_QC:NON_EMPTY_RETRIEVAL_ON_EMPTY_POLICY:{c['case_id']}")
        if policy == "必须召回并应用" and (not c["expected_retrieval"] or not gold_ids):
            errors.append(f"SEMANTIC_QC:EMPTY_EVIDENCE_ON_REUSE:{c['case_id']}")

    # Verify final_gold_memory_state structured KQI matches realized Stage A non-noise KQI
    for tid, st in (sample.get("final_gold_memory_state") or {}).items():
        if st.get("有效基线") and st.get("有效基线") != "空":
            track_evs = [
                e for e in sample["stage_a_events"] if e["track_id"] == tid and not e["is_noise"]
            ]
            if not track_evs:
                errors.append(f"SEMANTIC_QC:MEMORY_WITHOUT_STAGE_A_EVENTS:{tid}")
            elif st.get("标准参数") and not any(e.get("kqi") == st["标准参数"] for e in track_evs):
                errors.append(f"SEMANTIC_QC:MEMORY_KQI_MISMATCH_STAGE_A:{tid}")
    return errors


def qc_similarity_and_diversity(
    samples: list[dict[str, Any]],
    *,
    max_jaccard: float = 0.85,
) -> dict[str, Any]:
    """QC Gate 3: Structural fingerprint uniqueness, pairwise Jaccard similarity, and diversity stats."""
    errors: list[str] = []
    seen_fp: dict[str, str] = {}
    pair_sims: list[dict[str, Any]] = []

    for s in samples:
        fp = s["combo_fingerprint"]
        uid = s["persona_id"]
        if fp in seen_fp:
            errors.append(f"SIMILARITY_QC:DUPLICATE_COMBO_FINGERPRINT:{uid}=={seen_fp[fp]}({fp})")
        else:
            seen_fp[fp] = uid

    for i in range(len(samples)):
        for j in range(i + 1, len(samples)):
            ti = set(samples[i]["factor_tokens"])
            tj = set(samples[j]["factor_tokens"])
            sim = len(ti & tj) / max(1, len(ti | tj))
            pair_sims.append({"a": samples[i]["persona_id"], "b": samples[j]["persona_id"], "jaccard": round(sim, 4)})
            if sim > max_jaccard:
                errors.append(f"SIMILARITY_QC:HIGH_JACCARD:{samples[i]['persona_id']}&{samples[j]['persona_id']}={sim:.3f}>{max_jaccard}")

    apps = Counter(e["app"] for s in samples for e in s["stage_a_events"])
    venues = Counter(s["materials_used"]["main_venue_cell"]["venue"] for s in samples)
    anchors = Counter(s["materials_used"]["anchor_date"] for s in samples)
    tasks = Counter(c["task_id"] for s in samples for c in s["stage_b_eval_cases"])
    return {
        "passed": not errors,
        "errors": errors,
        "unique_combos": len(seen_fp),
        "pairwise_jaccard": pair_sims,
        "diversity": {
            "unique_apps": len(apps),
            "unique_main_venues": len(venues),
            "unique_anchor_dates": len(anchors),
            "unique_stage_b_tasks": len(tasks),
            "app_counts": dict(apps),
        },
        "embedding_dedup_hook": "llm_generator._dedup_probes_with_embeddings (enabled when --use-llm)",
    }


class FactorComboLedger:
    """Persistent JSONL ledger storing factor combinations for incremental dedup & explicit variant tracking."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.records: list[dict[str, Any]] = []
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    self.records.append(json.loads(line))

    def known_fingerprints(self) -> set[str]:
        return {r["combo_fingerprint"] for r in self.records}

    def known_variants(self) -> set[tuple[str, int]]:
        return {(r["combo_fingerprint"], int(r["variant_seed"])) for r in self.records}

    def register(
        self,
        sample: dict[str, Any],
        *,
        allow_variant: bool = False,
        qc_passed: bool = True,
    ) -> tuple[bool, str]:
        fp = sample["combo_fingerprint"]
        vseed = int(sample["variant_seed"])
        if not qc_passed:
            return False, "qc_failed"
        if fp in self.known_fingerprints():
            if not allow_variant:
                return False, "duplicate_combo_skipped"
            if (fp, vseed) in self.known_variants():
                return False, "duplicate_variant_skipped"
        rec = {
            "combo_fingerprint": fp,
            "variant_seed": vseed,
            "is_variant": fp in self.known_fingerprints(),
            "sample_id": sample["persona_id"],
            "anchor_date": sample["materials_used"]["anchor_date"],
            "main_venue": sample["materials_used"]["main_venue_cell"]["venue"],
            "selected_tasks": sample["source_plan_summary"]["selected_ids"],
            "factor_tokens": sample["factor_tokens"],
            "qc_passed": qc_passed,
        }
        self.records.append(rec)
        return True, "variant_recorded" if rec["is_variant"] else "new_combo_recorded"

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(r, ensure_ascii=False, sort_keys=True) for r in self.records]
        self.path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def export_hierarchical_pilot(
    out_dir: Path,
    samples: list[dict[str, Any]],
    rule_engine: BusinessRuleEngine,
    qc_summary: dict[str, Any],
) -> dict[str, Any]:
    """Export dual-view JSONL (agent_inputs + eval_ground_truth + unidirectional_stream) & verify isolation."""
    out_dir.mkdir(parents=True, exist_ok=True)
    agent_rows = [build_clean_agent_input_record(s) for s in samples]
    gold_rows = [
        dict(s, evaluation_stream=build_unidirectional_eval_stream(s, agent_view=False))
        for s in samples
    ]
    stream_rows = [
        {
            "persona_id": r["persona_id"],
            "step_count": len(r["evaluation_stream"]),
            "evaluation_stream": r["evaluation_stream"],
        }
        for r in agent_rows
    ]

    agent_dir = out_dir / "agent_inputs"
    gt_dir = out_dir / "eval_ground_truth"
    agent_dir.mkdir(parents=True, exist_ok=True)
    gt_dir.mkdir(parents=True, exist_ok=True)

    def _write_jsonl(p: Path, rows: list[dict[str, Any]]) -> str:
        content = "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in rows) + "\n"
        p.write_text(content, encoding="utf-8")
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    h_agent = _write_jsonl(agent_dir / "eval.jsonl", agent_rows)
    h_gt = _write_jsonl(gt_dir / "eval.jsonl", gold_rows)
    h_stream = _write_jsonl(out_dir / "unidirectional_stream.jsonl", stream_rows)
    # Also write convenient top-level copies matching deliverable naming
    _write_jsonl(out_dir / "agent_view.jsonl", agent_rows)
    _write_jsonl(out_dir / "eval_gt.jsonl", gold_rows)

    isolation_errors = verify_exported_dual_view_isolation(out_dir)
    if isolation_errors:
        logger.warning("Dual-view isolation failed: %s", isolation_errors)

    manifest = {
        "sample_count": len(samples),
        "hashes": {
            "agent_view_sha256": h_agent,
            "eval_gt_sha256": h_gt,
            "unidirectional_stream_sha256": h_stream,
        },
        "dual_view_isolation_passed": not isolation_errors,
        "dual_view_isolation_errors": isolation_errors,
        "qc_summary": qc_summary,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest
