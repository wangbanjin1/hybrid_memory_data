"""Publish the 5 real dynamic pilot samples as an EvalBench Studio test batch.

Creates ``runs/batch_dyn_pilot_05_20261227/`` with full Studio-compatible artifacts
(``agent_inputs/Eval.jsonl``, ``eval_ground_truth/Eval.jsonl``, ``manifest.json``,
``run_summary.json``, ``qc_report.json``, ``resolved_config.json``, ``user_plans.json``,
``read_only_env/``) without mutating the formal rolling SQLite ledger.
"""

from __future__ import annotations

import copy
import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.pipeline.config import load_config
from src.pipeline.capability_plan import build_capability_plan_from_gold
from src.pipeline.dynamic_engine import (
    TICKET_EVENT_KINDS,
    DynamicStory,
    _build_canonical_snapshots,
)
from src.pipeline.dynamic_factor_pipeline import (
    TASK_METADATA,
    session_tasks,
    run_dynamic_qc_gate,
)
from src.pipeline.rolling_profile_builder import load_full_persona_pool
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
SRC_JSON = ROOT / "动态评测样本重构" / "五样本实产预览" / "实际样本_5条.json"
REF_RUN = ROOT / "runs" / "archived" / "batch_07_20261226_075103"
TARGET_RUN_ID = "batch_dyn_pilot_05_20261227"
TARGET_DIR = ROOT / "runs" / "archived" / TARGET_RUN_ID

APP_TO_BIZ = {
    "tencentmeeting": "meeting",
    "bilibili_vod": "video",
    "wangzherongyao_game": "game",
    "huya_live": "openlive",
}


def _to_stage_a_event(uid: str, ev: dict[str, Any], seq: int) -> dict[str, Any]:
    is_tkt = ev["类型"] in TICKET_EVENT_KINDS
    nid = f"{uid}_{ev['编号']}"
    if is_tkt:
        c = ev["内容"]
        app_id = c["app_id"]
        is_fail = c["execution_result"] != "成功"
        return {
            "node_id": nid,
            "seq": seq,
            "carrier": "ticket",
            "input_modality": "ticket",
            "app": app_id,
            "business_id": c.get("business_id") or APP_TO_BIZ.get(app_id, "meeting"),
            "sub_service": c["sub_service"],
            "cell_id": c["cell_id"],
            "venue": c["venue"],
            "timestamp": ev["发生时刻"],
            "occurred_at": ev["发生时刻"],
            "ended_at": c["end_time"],
            "uploaded_at": ev["可见时刻"],
            "mos_observed": c["mos_score"],
            "mos_audit": c.get("mos_audit"),
            "run_status": "stalling" if is_fail else "smooth",
            "passive_degradation": is_fail,
            "role": "stalling_trigger" if is_fail else ("late_receipt" if ev["类型"] == "迟到回执" else "habit_ticket"),
            "event_role": "stalling_trigger" if is_fail else ("late_receipt" if ev["类型"] == "迟到回执" else "habit_ticket"),
            "scope": ev["子线"],
            "resolved_scope": c["venue"],
            "coop_mode": "ticket_only",
            "kpi": c["params"],
            "ticket_payload": c,
            "structured_label": {
                "intent_count": "单意图(1)",
                "business_scene": c["sub_service"],
                "app_id": app_id,
                "should_write_memory": "不写入(防污染)" if is_fail else "应写入",
            },
            "memory_events": [],
            "driven_by_dimensions": ev.get("评测能力") or ["记忆生命周期"],
            "module_id": "dynamic_stage4",
            "gold_semantic_count": 1 if ev.get("预期记忆变化", {}).get("应写入") else 0,
            "gold_procedural_count": 0,
            "gold_superseded_count": 0,
        }

    # Historical dialogue event (use real rendered reference dialogue if present)
    is_semi = ev["输入形态"] == "半结构化"
    ref_final = ev["参考动作"][-1]
    if ev.get("参考对话"):
        turns = [
            {
                "role": "user" if t["角色"] == "User" else "assistant",
                "content": t["内容"],
                "action": t.get("参考动作", ""),
            }
            for t in ev["参考对话"]
        ]
    else:
        u_txt = ev["内容"] if isinstance(ev["内容"], str) else json.dumps(ev["内容"], ensure_ascii=False)
        turns = [{"role": "user", "content": u_txt}]

    return {
        "node_id": nid,
        "seq": seq,
        "carrier": "dialogue",
        "input_modality": "semi_structured_3gpp_opt1" if is_semi else "natural_language",
        "app": "tencentmeeting",
        "business_id": "meeting",
        "sub_service": "会议",
        "cell_id": "",
        "venue": "",
        "timestamp": ev["发生时刻"],
        "occurred_at": ev["发生时刻"],
        "ended_at": ev["可见时刻"],
        "uploaded_at": ev["可见时刻"],
        "mos_observed": 4.4,
        "run_status": "smooth",
        "passive_degradation": False,
        "role": "consult_noise" if ref_final["动作"] in ("结束", "拒绝", "撤销") else "history_dialogue",
        "event_role": "consult_noise" if ref_final["动作"] in ("结束", "拒绝", "撤销") else "history_dialogue",
        "scope": ev["子线"],
        "resolved_scope": ev["子线"],
        "coop_mode": "dialogue_with_ticket",
        "dialogue_turns": turns,
        "ticket_payload": None,
        "structured_label": {
            "intent_count": "单意图(1)",
            "business_scene": ev["子线"],
            "should_write_memory": "不写入(防污染)" if ref_final["动作"] in ("结束", "拒绝", "撤销") else "应写入",
        },
        "memory_events": [],
        "driven_by_dimensions": ev.get("评测能力") or ["记忆生命周期"],
        "module_id": "dynamic_stage4",
        "gold_semantic_count": 1 if ev.get("预期记忆变化", {}).get("应写入") else 0,
        "gold_procedural_count": 0,
        "gold_superseded_count": 0,
    }


def _to_stage_b_case(
    uid: str,
    st: dict[str, Any],
    ev: dict[str, Any],
    matched_tasks: list[str],
) -> dict[str, Any]:
    tid = matched_tasks[0] if matched_tasks else "UNMAPPED"
    current = ev["类型"] == "当前会话"
    suffix = "01" if current else "H_" + ev["编号"]
    t_title, imode, t_group = TASK_METADATA.get(tid, ("待映射 · " + "、".join(ev["评测能力"]), "", ""))
    is_semi = ev["输入形态"] == "半结构化"
    is_struct = ev["输入形态"] == "结构化"
    u_txt = ev["内容"] if isinstance(ev["内容"], str) else json.dumps(ev["内容"], ensure_ascii=False)
    ref_final = ev["参考动作"][-1]
    ev_refs = list(dict.fromkeys((x if x.startswith(uid+"_") else f"{uid}_{x}") for a in ev["参考动作"] for x in a["引用证据"]))
    banned_refs = [x if x.startswith(uid+"_") else f"{uid}_{x}" for x in (ev.get("禁用证据") or [])]
    tpl = (ref_final.get("模板") or [{}])[0]

    follow_ups = [
        {
            "trigger_field": r["字段"],
            "action_type": r["触发动作"],
            "user_reply": r["回复值"],
            "updated_params": r.get("更新参数") or {},
        }
        for r in (ev.get("可按需披露") or [])
    ]

    case = {
        "case_id": f"{uid}_T{suffix}_{tid}",
        "session_event_id": ev["编号"],
        "subline": ev["子线"],
        "candidate_tasks": matched_tasks,
        "cross_line_basis": ev.get("跨线依据", {}),
        "persona_id": uid,
        "partition": "Eval",
        "task_id": tid,
        "task_title": t_title,
        "task_group": t_group,
        "subtype_id": tid,
        "subtype_cn": t_title,
        "primary_tag": t_group,
        "secondary_tags": [],
        "polarity": "negative" if "_NEG_" in tid or ref_final["动作"] in ("撤销","拒绝","结束") else "positive",
        "case_kind": "dynamic_stream",
        "input_modality": "semi_structured_3gpp_opt1" if is_semi else ("structured_ue_draft" if is_struct else "natural_language"),
        "user_turn1": u_txt,
        "user_turn1_structured_opt1": ev["内容"] if is_semi else None,
        "follow_up_turns": follow_ups,
        "query_timestamp": ev["发生时刻"],
        "checkpoint_anchor": "StageA_End" if current else "Before_" + ev["编号"],
        "requires_memory": bool(ev_refs),
        "gold_evidence_node_ids": ev_refs,
        "forbidden_evidence_node_ids": banned_refs,
        "expected_interaction_mode": imode,
        "reference_action": {
            "final_action": ref_final["动作"],
            "reference_turns": ev["参考轮次"],
            "allowed_extra_clarify_turns": ev.get("允许额外澄清轮数", 0),
            "allowed_alt_fields": ev.get("允许替代字段") or [],
            "reference_sequence": ev["参考动作"],
        },
        "user_simulator_spec": {
            "dynamic_mode": "dual_controlled_on_live_eval",
            "disclosure_rules": ev.get("可按需披露") or [],
            "reference_turns": ev["参考轮次"],
            "max_turns": ev["参考轮次"] + int(ev.get("允许额外澄清轮数", 0)),
        },
        "gold_intent_template": (
            {
                "app": tpl.get("app", ""),
                "app_cn": tpl.get("对象", ""),
                "business_id": tpl.get("business_id", ""),
                "sub_service": tpl.get("用途", ""),
                "target_date": tpl.get("target_date", ""),
                "start_time": tpl.get("start_time", ""),
                "end_time": tpl.get("end_time", ""),
                "duration_min": tpl.get("duration_min"),
                "kqi": tpl.get("kqi") or {},
                "required_kqi_keys": tpl.get("required_kqi_keys") or [],
                "optional_kqi_keys": tpl.get("optional_kqi_keys") or [],
                "optional_kqi_included": bool(tpl.get("optional_kqi_included")),
            }
            if tpl
            else None
        ),
        "expected_gt": {
            "expected_action": (("clarify_then_deliver" if ev["参考轮次"] > 1 else "fast_path") if tpl else ref_final["动作"]),
            "required_memory_count": len(ev_refs),
            "required_history_node_ids": ev_refs,
            "forbidden_history_node_ids": banned_refs,
            "expected_slots": tpl,
            "expected_memory_change": ev.get("预期记忆变化") or {},
            "check_rule": ev.get("题目设计用意") or "、".join(ev["评测能力"]),
        },
        "primitive": tid,
        "probe_spec": {"explicit_slots": tpl, "forbidden_tokens": []},
        "retrieval_eval_spec": {
            "required_node_ids": ev_refs,
            "forbidden_node_ids": banned_refs,
        },
        "gold_3gpp_intent": ev["内容"] if is_semi else None,
        "capability_plan": {"abilities": ev.get("评测能力") or []},
        "expression_tags": [ev["输入形态"]],
        "speech_act_style": "direct_command",
        "time_expr_style": "digital_24h_range",
        "kqi_expr_style": "explicit_numeric",
        "frequency_band": "cold_start" if len(st["事件"]) == 1 else "unspecified",
        "cited_event_count": len(ev_refs),
        "read_only_sources_needed": [],
        "eval_focus": ev.get("题目设计用意") or "、".join(ev["评测能力"]),
        "is_composite": False,
        "is_e4_heldout": False,
        "complexity_tier": "L2",
    }
    if case["gold_intent_template"]:
        case["capability_plan"].update(build_capability_plan_from_gold(case["gold_intent_template"]))
    return case


def _build_dynamic_overview_blocks(
    sorted_events: list[dict[str, Any]],
    canon_snaps: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Derive data-driven session_summary, causal_chains, and evolution_stages from events."""
    ev_by_id = {e["编号"]: e for e in sorted_events}
    ticket_events = [e for e in sorted_events if e["类型"] in TICKET_EVENT_KINDS]
    session_events = [e for e in sorted_events if e["类型"] not in TICKET_EVENT_KINDS]

    def _ev_label(eid: str) -> str:
        ev = ev_by_id.get(eid)
        if not ev:
            return eid
        if ev["类型"] in TICKET_EVENT_KINDS:
            return f"{eid} {'迟到回执' if ev['类型'] == '迟到回执' else '网元单据'}"
        return f"{eid} {ev['输入形态']}会话"

    # 1. Causal chains (grouped by storyline mechanism directly from events)
    causal_chains: list[dict[str, Any]] = []
    # (a) Habit formation chains from ticket memory writes
    for ev in ticket_events:
        writes = (ev.get("预期记忆变化") or {}).get("应写入") or {}
        if not writes:
            continue
        app_cn = (ev.get("内容") or {}).get("app_cn") or ""
        same_app_tkts = [
            t
            for t in ticket_events
            if t["发生时刻"] <= ev["发生时刻"]
            and (t.get("内容") or {}).get("app_cn") == app_cn
            and (t.get("内容") or {}).get("execution_result") == "成功"
        ]
        related_sessions = [
            s["编号"]
            for s in session_events
            if ev["编号"] in [r for a in (s.get("参考动作") or []) for r in (a.get("引用证据") or [])]
        ]
        t_start = same_app_tkts[0]["发生时刻"][5:10] if same_app_tkts else ev["发生时刻"][5:10]
        t_end = ev["发生时刻"][5:10]
        causal_chains.append(
            {
                "id": f"chain_habit_{ev['编号']}",
                "period": f"{t_start} ~ {t_end}",
                "period_tag": "贯穿多日" if t_start != t_end else "单日触发",
                "abilities": ["记忆生命周期", "分级意图理解"],
                "title": f"{app_cn}常用习惯建立",
                "arrangement": f"累计 {len(same_app_tkts)} 次{app_cn}自主成功网元单据，达到稳定习惯阈值并形成长期偏好基线",
                "target_memories": [f"常用稳定习惯：{k} = {v}" for k, v in writes.items()],
                "source_nodes": [{"id": t["编号"], "label": _ev_label(t["编号"])} for t in same_app_tkts],
                "session_nodes": related_sessions,
            }
        )

    # (b) TTL override & rollback chain
    for ev in session_events:
        if not ev.get("临时有效期至"):
            continue
        writes = (ev.get("预期记忆变化") or {}).get("应写入") or {}
        rollback_sessions = [
            s["编号"]
            for s in session_events
            if (s.get("预期记忆变化") or {}).get("回退后应生效")
        ]
        hit_sessions = [
            s["编号"]
            for s in session_events
            if ev["编号"] in [r for a in (s.get("参考动作") or []) for r in (a.get("引用证据") or [])]
        ]
        causal_chains.append(
            {
                "id": f"chain_ttl_{ev['编号']}",
                "period": f"{ev['发生时刻'][5:10]} ~ {ev['临时有效期至'][5:10]}",
                "period_tag": "临时生效",
                "abilities": ["记忆生命周期"],
                "title": "临时偏好覆盖与到期自动回退",
                "arrangement": f"对话中明确设置临时覆盖（有效期至 {ev['临时有效期至'][5:16].replace('T', ' ')}），有效期内优先命中新值，过期后回退长期基线",
                "target_memories": [f"临时覆盖：{k} = {v}（到期后恢复长期基线）" for k, v in writes.items()],
                "source_nodes": [{"id": ev["编号"], "label": _ev_label(ev["编号"])}],
                "session_nodes": list(dict.fromkeys(hit_sessions + rollback_sessions)),
            }
        )

    # 直接引用某次成功记录，与多次重复形成的长期偏好分开。
    specific_tickets = set()
    for ev in ticket_events:
        if ev["类型"] != "网元单据" or (ev.get("预期记忆变化") or {}).get("应写入"):
            continue
        hits = [s["编号"] for s in session_events if any(
            ev["编号"] in (a.get("引用证据") or []) for a in s.get("参考动作") or []
        ) and ev["编号"] not in (s.get("跨线依据") or {})]
        if not hits:
            continue
        specific_tickets.add(ev["编号"])
        c = ev["内容"]
        causal_chains.append({
            "id": f"chain_ticket_{ev['编号']}", "period": ev["发生时刻"][5:10],
            "period_tag": "单次记录", "abilities": ["记忆召回"],
            "title": f"沿用上次{c['app_cn']}的配置", "arrangement": c["purpose"],
            "target_memories": ["按用户指定的那次记录补全参数，本次明确提出的要求优先。"],
            "source_nodes": [{"id": ev["编号"], "label": _ev_label(ev["编号"])}],
            "session_nodes": hits,
        })

    # (c) Late receipt chain
    for ev in ticket_events:
        if ev["类型"] != "迟到回执":
            continue
        c = ev.get("内容") or {}
        hit_sessions = [
            s["编号"]
            for s in session_events
            if ev["编号"] in [r for a in (s.get("参考动作") or []) for r in (a.get("引用证据") or [])]
        ]
        causal_chains.append(
            {
                "id": f"chain_late_{ev['编号']}",
                "period": f"{ev['发生时刻'][5:10]} → {ev['可见时刻'][5:10]}",
                "period_tag": "延迟回传",
                "abilities": ["记忆生命周期", "分级意图理解"],
                "title": "什么时候可以引用这张单据？",
                "arrangement": f"业务发生在 {ev['发生时刻'][5:16].replace('T', ' ')}，系统到 {ev['可见时刻'][5:16].replace('T', ' ')} 才收到单据。收到前不能引用，收到后可用于回答相关请求。",
                "target_memories": [f"延迟补齐证据：{c.get('app_cn', '')} {c.get('params', {})}"],
                "source_nodes": [{"id": ev["编号"], "label": _ev_label(ev["编号"])}],
                "session_nodes": hit_sessions,
            }
        )

    # (d) Anti-pollution / noise filtering chain (failed tickets, consult noise, OOD, side-track)
    noise_nodes: list[dict[str, str]] = []
    for ev in sorted_events:
        is_fail = ev["类型"] in TICKET_EVENT_KINDS and (ev.get("内容") or {}).get("execution_result") != "成功"
        is_forbidden_write = bool((ev.get("预期记忆变化") or {}).get("禁止写入键"))
        is_ood = ev["类型"] not in TICKET_EVENT_KINDS and (ev.get("参考动作") or [{}])[-1].get("动作") == "拒绝"
        if is_fail or is_forbidden_write or is_ood:
            noise_nodes.append({"id": ev["编号"], "label": _ev_label(ev["编号"])})
    if noise_nodes:
        guard_sessions = [
            s["编号"]
            for s in session_events
            if (s.get("禁用证据") or (s.get("预期记忆变化") or {}).get("禁止写入键") or (s.get("参考动作") or [{}])[-1].get("动作") == "拒绝")
        ]
        causal_chains.append(
            {
                "id": "chain_guard_noise",
                "period": f"{ev_by_id[noise_nodes[0]['id']]['发生时刻'][5:10]} ~ {ev_by_id[noise_nodes[-1]['id']]['发生时刻'][5:10]}",
                "period_tag": "防污染拦截",
                "abilities": ["记忆生命周期", "分级意图路由"],
                "title": "异常单据 / 纯咨询 / 域外噪音过滤（防误写入与防误召回）",
                "arrangement": "穿插弱覆盖卡顿失败单、未执行的纯咨询或域外请求，验证不会污染长期习惯记忆，且后续检索不误召回干扰证据",
                "target_memories": ["防误写入与防误召回约束：卡顿异常单、纯咨询与域外请求不入长期偏好，主支线相互隔离"],
                "source_nodes": noise_nodes,
                "session_nodes": list(dict.fromkeys(guard_sessions)),
            }
        )

    # 2. Session summary table (aligned with QaWorkbenchPage reference table + full eval dimensions)
    has_ttl_before_ts = [e["发生时刻"] for e in session_events if e.get("临时有效期至")]
    ttl_until_ts = [e["临时有效期至"] for e in session_events if e.get("临时有效期至")]
    late_vis_ts = [e["可见时刻"] for e in ticket_events if e["类型"] == "迟到回执"]
    habit_ts = [
        e["发生时刻"]
        for e in ticket_events
        if (e.get("预期记忆变化") or {}).get("应写入")
    ]

    session_summary: list[dict[str, Any]] = []
    for s in session_events:
        ref_acts = s.get("参考动作") or []
        final_act_raw = ref_acts[-1]["动作"] if ref_acts else "—"
        final_act = "闭环" if final_act_raw == "交付" else final_act_raw
        cited = list(dict.fromkeys(r for a in ref_acts for r in (a.get("引用证据") or [])))
        banned = s.get("禁用证据") or []
        mem_exp = s.get("预期记忆变化") or {}
        disc = s.get("可按需披露") or []
        ts = s["发生时刻"]
        is_current = s["类型"] == "当前会话"

        # (a) 考察类型: 纯意图 / 意图＋记忆 / 记忆写入更新 / 反例边界拦截
        if final_act == "记录偏好":
            eval_category = "记忆写入更新"
            eval_cat_tone = "ok"
        elif final_act in ("拒绝", "结束"):
            eval_category = "反例边界拦截"
            eval_cat_tone = "purple"
        elif cited or mem_exp.get("回退后应生效") or banned:
            eval_category = "意图＋记忆"
            eval_cat_tone = "blue"
        else:
            eval_category = "纯意图"
            eval_cat_tone = "gray"

        # (b) 考察主维度（正/反） & 交叉兼考维度
        triggers = [d.get("触发动作", "") for d in disc]
        cross_dims: list[str] = []
        if final_act == "拒绝":
            primary_dim = "分级意图路由 · 域外请求拒识（反例）"
            polarity = "反例"
        elif mem_exp.get("禁止写入键"):
            primary_dim = "记忆生命周期 · 假设咨询防误写（反例）"
            polarity = "反例"
            cross_dims.append("分级意图路由（仅咨询不建单）")
        elif "改口" in triggers:
            primary_dim = "多轮会话交互 · 中途改口清除旧约束（正向）"
            polarity = "正向"
            cross_dims.append("半结构化解析" if s["输入形态"] == "半结构化" else "覆盖历史默认习惯")
        elif "撤销" in triggers:
            primary_dim = "多轮会话交互 · 追问确认后撤销（反例）"
            polarity = "反例"
            cross_dims.append("记忆防污染（撤销不入偏好）")
        elif disc:
            primary_dim = "多轮会话交互 · 缺参慢路径精准追问（正向）"
            polarity = "正向"
            if not ticket_events:
                cross_dims.append("冷启动零历史防盲猜")
        elif mem_exp.get("回退后应生效"):
            primary_dim = "记忆生命周期 · 临时偏好到期自动回退（正向）"
            polarity = "正向"
            if banned:
                cross_dims.append("咨询噪音与支线隔离过滤")
        elif s.get("跨线依据"):
            primary_dim = "跨线时间关联与本线参数召回"
            polarity = "正向"
            cross_dims.extend(s["跨线依据"].values())
        elif final_act == "记录偏好" and not s.get("临时有效期至"):
            primary_dim = "、".join(s["评测能力"])
            polarity = "正向"
        elif s.get("临时有效期至"):
            primary_dim = "记忆生命周期 · 临时偏好覆盖（带有效期）（正向）"
            polarity = "正向"
            cross_dims.append("保留长期基线以备回退")
        elif specific_tickets.intersection(cited):
            primary_dim = "按用户描述找出对应的历史单据（正向）"
            polarity = "正向"
            if banned:
                cross_dims.append("排除无关或失败的记录")
        elif any(ev_by_id.get(cid, {}).get("类型") == "迟到回执" for cid in cited):
            primary_dim = "记忆生命周期 · 收到单据后能否正确引用（正向）"
            polarity = "正向"
            if banned:
                cross_dims.append("运行质量筛选（排除卡顿单）＋主支线隔离")
            if any((t.get("optional_kqi_included")) for t in (ref_acts[-1].get("模板") or [])):
                cross_dims.append("含用户显式可选 KQI 参数")
        elif s.get("参数记忆绑定"):
            primary_dim = "记忆更新后召回最新约定"
            polarity = "正向"
            cross_dims.append("排除已被替换的旧值")
        elif cited:
            if any(ev_by_id.get(cid, {}).get("临时有效期至") for cid in cited):
                primary_dim = "记忆生命周期 · 临时偏好有效期内优先命中（正向）"
            else:
                primary_dim = "记忆生命周期 · 常用长期习惯召回复用（正向）"
            polarity = "正向"
            if banned:
                cross_dims.append("异常单据/噪音证据过滤")
            if s["输入形态"] in ("半结构化", "结构化"):
                cross_dims.append(f"{s['输入形态']}输入解析")
        else:
            primary_dim = "分级意图理解 · 单轮明确诉求直接解析（正向）"
            polarity = "正向"
            if s["子线"] != "主线":
                cross_dims.append("支线独立场景（主支线隔离）")

        # (c) 记忆依赖与记忆类型（单种记忆 / 多类协同 / 免记忆 / 反例防污染）
        if cited or mem_exp.get("回退后应生效"):
            cited_types = set()
            for cid in cited:
                cev = ev_by_id.get(cid) or {}
                if cid in specific_tickets or cev.get("类型") == "迟到回执" or cid in s.get("跨线依据", {}):
                    cited_types.add("情景记忆")
                elif cev.get("临时有效期至"):
                    cited_types.add("临时语义记忆")
                else:
                    cited_types.add("语义记忆")
            if len(cited_types) == 1:
                mtype = next(iter(cited_types))
                mem_dep = f"单种记忆 · {mtype}（溯源 {len(cited)} 条）"
            else:
                mem_dep = f"多类记忆协同 · {'＋'.join(sorted(cited_types))}（溯源 {len(cited)} 条）"
            mem_dep_tone = "blue"
        elif mem_exp.get("禁止写入键") or final_act in ("拒绝", "撤销") or banned:
            mem_dep = "记忆反例 · 防误写/防误召回"
            mem_dep_tone = "purple"
        elif mem_exp.get("应写入"):
            mem_dep = "单种记忆 · 写入临时语义记忆" if s.get("临时有效期至") else "单种记忆 · 写入语义记忆"
            mem_dep_tone = "ok"
        elif not ticket_events:
            mem_dep = "免记忆 · 冷启动（0历史防盲猜）"
            mem_dep_tone = "gray"
        else:
            mem_dep = "免记忆 · 独立意图"
            mem_dep_tone = "gray"

        # (d) 交互类型
        if "改口" in triggers:
            inter_type = f"中途改口重算（{s.get('参考轮次', 2)}轮）"
        elif "撤销" in triggers:
            inter_type = f"追问确认撤销（{s.get('参考轮次', 2)}轮）"
        elif disc:
            inter_type = f"参数补全（{s.get('参考轮次', 2)}轮）"
        elif final_act == "拒绝":
            inter_type = "域外拒识（不触发执行）"
        elif final_act == "结束":
            inter_type = "业务咨询（不触发执行）"
        elif final_act == "记录偏好":
            inter_type = "偏好设置（写入记忆）"
        elif cited:
            inter_type = "单轮记忆依赖"
        else:
            inter_type = "直接解析"

        # (e) 挂载阶段
        if not ticket_events:
            mount_stage = "冷启动（0历史）"
        elif is_current:
            if mem_exp.get("回退后应生效"):
                mount_stage = "临时覆盖到期后（最终阶段）"
            elif late_vis_ts and ts >= late_vis_ts[0]:
                mount_stage = "收到单据后"
            else:
                mount_stage = "全历史结束"
        elif s.get("临时有效期至"):
            mount_stage = "阶段中 · 设置临时覆盖"
        elif has_ttl_before_ts and ttl_until_ts and has_ttl_before_ts[0] < ts <= ttl_until_ts[0]:
            mount_stage = "临时覆盖有效期内"
        elif late_vis_ts and ts < late_vis_ts[0]:
            mount_stage = "收到单据前"
        elif habit_ts and ts >= habit_ts[0]:
            mount_stage = "习惯基线形成后"
        else:
            mount_stage = "历史演进中"

        matched_chains = [
            c["title"]
            for c in causal_chains
            if s["编号"] in c["session_nodes"]
            or any(n["id"] == s["编号"] for n in c["source_nodes"])
        ]
        session_summary.append(
            {
                "event_id": s["编号"],
                "event_type": s["类型"],
                "subline": s["子线"],
                "eval_category": eval_category,
                "eval_cat_tone": eval_cat_tone,
                "primary_dim": primary_dim,
                "polarity": polarity,
                "cross_dims": "；".join(cross_dims) if cross_dims else "-",
                "abilities": s.get("评测能力") or [],
                "causal_titles": matched_chains,
                "memory_dep": mem_dep,
                "memory_dep_tone": mem_dep_tone,
                "interaction_type": inter_type,
                "input_modality": s["输入形态"],
                "mount_stage": mount_stage,
                "final_action": final_act,
                "ref_turns": s.get("参考轮次", 1),
            }
        )

    # 3. Memory evolution stages (key checkpoints across time)
    evolution_stages: list[dict[str, Any]] = []
    stage_idx = 0
    for ev in sorted_events:
        mem_exp = ev.get("预期记忆变化") or {}
        is_habit = bool(mem_exp.get("应写入")) and not ev.get("临时有效期至")
        is_ttl = bool(ev.get("临时有效期至"))
        is_late = ev["类型"] == "迟到回执"
        is_final = ev["类型"] == "当前会话"
        if not (is_habit or is_ttl or is_late or is_final):
            continue
        stage_idx += 1
        snap_before = canon_snaps[ev["编号"]]
        mem_after = copy.deepcopy(snap_before.记忆状态)
        if mem_exp.get("应写入"):
            mem_after.update(mem_exp["应写入"])
        if mem_exp.get("回退后应生效"):
            mem_after.update(mem_exp["回退后应生效"])
        if is_habit:
            stage_title = f"阶段{stage_idx} · 常用习惯基线形成"
            badge = "多次重复形成常用习惯"
            badge_tone = "ok"
            detail = f"截至 {ev['编号']} 形成稳定偏好：{', '.join(f'{k}={v}' for k, v in mem_exp['应写入'].items())}"
        elif is_ttl:
            stage_title = f"阶段{stage_idx} · 临时偏好覆盖生效"
            badge = "临时覆盖（带有效期）"
            badge_tone = "warn"
            detail = f"叠加临时偏好：{', '.join(f'{k}={v}' for k, v in mem_exp['应写入'].items())}（有效期至 {ev['临时有效期至'][5:16].replace('T', ' ')}）"
        elif is_late:
            stage_title = f"阶段{stage_idx} · 系统收到延迟上报的单据"
            badge = "延迟回执补齐"
            badge_tone = "warn"
            c = ev.get("内容") or {}
            detail = f"发生于 {ev['发生时刻'][5:16].replace('T', ' ')} 的 {c.get('app_cn', '')} 成功单于此时回传可见，供后续检索调用"
        else:
            stage_title = f"阶段{stage_idx} · 当前评测最终状态"
            if mem_exp.get("回退后应生效"):
                badge = "临时到期自动回退"
                badge_tone = "blue"
                detail = f"临时偏好已过期，自动回退长期基线：{', '.join(f'{k}={v}' for k, v in mem_exp['回退后应生效'].items())}"
            elif not ticket_events:
                badge = "冷启动零历史状态"
                badge_tone = "gray"
                detail = "首次使用无历史偏好沉淀，严禁盲猜参数"
            else:
                badge = "最终记忆状态核验"
                badge_tone = "blue"
                detail = ev.get("记忆解决说明") or "基于全量可见历史完成当前会话闭环"

        blocked_here = [
            _ev_label(b)
            for b in (ev.get("禁用证据") or [])
        ]
        if is_final:
            for e0 in sorted_events:
                if (e0.get("预期记忆变化") or {}).get("禁止写入键"):
                    lbl = f"{e0['编号']} 纯咨询（防误写）"
                    if lbl not in blocked_here:
                        blocked_here.append(lbl)
        cited_here = list(dict.fromkeys(r for a in (ev.get("参考动作") or []) for r in (a.get("引用证据") or [])))
        src_nodes = [{"id": ev["编号"], "label": _ev_label(ev["编号"])}] + [
            {"id": cid, "label": _ev_label(cid)} for cid in cited_here if cid != ev["编号"]
        ]
        evolution_stages.append(
            {
                "stage_title": stage_title,
                "timestamp": ev["可见时刻"] if is_late else ev["发生时刻"],
                "cutoff_node": ev["编号"],
                "active_pref_count": len(mem_after),
                "active_prefs": mem_after,
                "badge": badge,
                "badge_tone": badge_tone,
                "detail": detail,
                "source_nodes": src_nodes,
                "blocked_items": blocked_here,
                "mounted_sessions": [ev["编号"]] if ev["类型"] not in TICKET_EVENT_KINDS else [],
            }
        )

    return session_summary, causal_chains, evolution_stages


def _public_ticket(payload):
    return {k:v for k,v in payload.items() if k not in {"purpose","mos_audit"}}


def _public_history(e):
    row = {k:e[k] for k in ("编号","发生时刻","可见时刻","类型","输入形态","内容")}
    if e["类型"] in TICKET_EVENT_KINDS:
        row["内容"] = _public_ticket(e["内容"])
    return row


def _public_stage_a(e):
    row = {k:v for k,v in e.items() if not k.startswith("gold_") and k not in {
        "structured_label","memory_events","mos_audit","role","event_role","driven_by_dimensions",
        "module_id","scope","resolved_scope","coop_mode",
    }}
    if e.get("ticket_payload"):
        row["ticket_payload"] = _public_ticket(e["ticket_payload"])
    if e.get("dialogue_turns"):
        row["dialogue_turns"] = [{"role":t["role"],"content":t["content"]} for t in e["dialogue_turns"]]
    return row


def _studio_preferences(state, uid, visible):
    result = {}
    for key,value in state.items():
        origins = [e for e in visible if e["预期记忆变化"]["应写入"].get(key) == value]
        result[key] = {"key":key, "value":value, "status":"active", "occurrence_count":len(origins),
                       "source_episodes":[f"{uid}_{e['编号']}" for e in origins]}
    return result


def load_preview_bundle():
    """沿用旧预览中的对话，按当前规则在会议结束时提供单据。"""
    items = json.loads(SRC_JSON.read_text(encoding="utf-8"))
    for item in items:
        story = item["动态样本"]
        if story["故事线编号"] != "REAL_002":
            continue
        events = {e["编号"]: e for e in story["事件"]}
        ticket = events["E11"]
        if ticket["类型"] != "迟到回执":
            continue
        data = ticket["内容"]
        ticket["类型"] = "网元单据"
        data["uploaded_at"] = ticket["可见时刻"] = data["end_time"]
        data["purpose"] = "这场腾讯会议使用了 720P 画质和 4Mbps 码率，可供后续会议参考。"
        events["E14"]["记忆解决说明"] = "沿用 E11 的腾讯会议配置（720P、时延不超过 40ms），并按用户要求将码率设为至少 4Mbps。排除游戏单据 E6、E13 和卡顿失败记录 E7。"
        story["名称"] = "会议配置复用与主支线区分"
        story["规划路径"] = [p.replace("回执到达顺序 / 旧回执迟到", "回执到达顺序 / 按序") for p in story["规划路径"]]
    return items


def publish_batch5_to_studio(*, bundle=None, run_id=TARGET_RUN_ID, runs_dir=ROOT / "runs") -> Path:
    if not run_id.replace("_", "").isalnum():
        raise ValueError("非法批次名称")
    if run_id == TARGET_RUN_ID and runs_dir == ROOT / "runs":
        raise ValueError("旧演示已退役，使用 scripts.branch_trial 生成多线演示")
    target = runs_dir / run_id
    if bundle is None:
        from scripts.generate_dynamic_batch5 import _build_real_five_samples, load_raw_persona_pool
        bundle = load_preview_bundle()
        # 旧预览没有保存渲染前规划，从原始生成器重建，禁止用已生成事件充当预期。
        refs = _build_real_five_samples(load_raw_persona_pool(), load_full_persona_pool(42),
                                        BusinessRuleEngine(load_config()["business_rules"]))
        for item, ref in zip(bundle, refs, strict=True):
            if not item.get("六维绑定明细", {}).get("因子规划"):
                item["六维绑定明细"] = ref["bind"]
                item["动态样本"]["规划路径"] = ref["story"].规划路径
        for item in bundle:
            item["动态样本"]["事件"].sort(key=lambda e: datetime.fromisoformat(e["发生时刻"]))
    if not bundle:
        raise ValueError("禁止发布空批次")
    cfg = load_config()
    rule_engine = BusinessRuleEngine(cfg["business_rules"])
    pool_by_seed = {u["source_seed_id"]: u for u in load_full_persona_pool(42)}

    gt_rows: list[dict[str, Any]] = []
    agent_rows: list[dict[str, Any]] = []
    user_plans: list[dict[str, Any]] = []
    qc_per_sample: list[dict[str, Any]] = []
    isolated_inputs = []
    total_cases = 0
    tkt_ratios: list[float] = []

    for item in bundle:
        pb = item["画像绑定"]
        bind_res = item.get("六维绑定明细") or {"方式": pb["匹配方式"], "原表序号": pb.get("原表序号")}
        st = item["动态样本"]
        uid = st["故事线编号"]
        story_obj = DynamicStory.model_validate(st)
        full_p = copy.deepcopy(pool_by_seed.get(pb["画像种子"]) or {})
        if not full_p:
            full_p = {
                "source_seed_id": pb["画像种子"],
                "archetype": pb["职业画像"],
                "package_cn": pb["套餐档位"],
                "location_mapping_hidden": pb.get("场所映射") or {},
                "speaking_style": pb.get("说话风格", ""),
            }
        qc = run_dynamic_qc_gate(story_obj, full_p, bind_res, rule_engine, published=True)
        qc_per_sample.append(qc)
        if not qc["all_passed"]:
            raise ValueError((uid,qc["errors"]))
        matched_tasks = qc["matched_tasks"]

        full_p["persona_id"] = uid
        full_p["partition"] = "Eval"
        full_p["profile_derivation"] = {
            "match_trace": bind_res.get("画像溯源"),
            "independent_base_attributes": {
                "source_seed_id": pb["画像种子"],
                "raw_pool_index": pb.get("原表序号"),
                "archetype": pb["职业画像"],
                "package_cn": pb["套餐档位"],
                "match_mode": pb["匹配方式"],
                "six_dim_demand": pb.get("六维需求") or {},
                "six_dim_support": pb.get("六维支持") or {},
                "dominant_apps": pb["常用应用"],
                "active_hours": pb["活跃时段"],
            },
            "factor_derived_behavioral": {
                "history_scope": "空白" if len(st["事件"]) == 1 else "已有",
                "planning_paths": st.get("规划路径") or [],
            },
            "consistent_simulation_settings": {
                "speaking_style": full_p.get("speaking_style", ""),
                "location_mapping_hidden": pb.get("场所映射") or {},
            },
        }

        # Sort historical events strictly chronologically before export
        hist_raw = sorted(
            [e for e in st["事件"] if e["类型"] != "当前会话"],
            key=lambda e: (e["发生时刻"], e["编号"]),
        )
        cur_ev = next(e for e in st["事件"] if e["类型"] == "当前会话")
        stage_a = [_to_stage_a_event(uid, e, idx) for idx, e in enumerate(hist_raw, 1)]
        if stage_a:
            tkt_ratios.append(sum(1 for e in stage_a if e["carrier"] == "ticket") / len(stage_a))
        sorted_events = sorted(st["事件"], key=lambda e: e["发生时刻"])
        canon_snaps = _build_canonical_snapshots(story_obj)
        sessions = [ev for ev in sorted_events if ev["类型"] not in TICKET_EVENT_KINDS]
        by_id = {e.编号:e for e in story_obj.事件}
        stage_b = []
        snaps = []
        for ev in sessions:
            case = _to_stage_b_case(uid, st, ev, session_tasks(story_obj,by_id[ev["编号"]]))
            stage_b.append(case)
            pos = sorted_events.index(ev)
            prior = [t for t in sorted_events[:pos] if t["可见时刻"] <= ev["发生时刻"]]
            case["visible_history_ids"] = [f"{uid}_{t['编号']}" for t in prior]
            # 独立会话只给已到达的原始事实，不带本题答案、未来会话或预期记忆。
            isolated_inputs.append({
                "故事线": uid, "会话": ev["编号"], "时间": ev["发生时刻"],
                "输入形态": ev["输入形态"], "首轮输入": ev["内容"],
                "可见历史": [_public_history(t) for t in prior],
            })
            state = canon_snaps[ev["编号"]]
            snaps.append({
                "checkpoint_label": case["checkpoint_anchor"],
                "node_id": case["visible_history_ids"][-1] if prior else None,
                "timestamp": ev["发生时刻"],
                "gold_memory_state": {"episodic_memory": [],
                    "semantic_memory": {"preferences": _studio_preferences(state.记忆状态, uid, prior), "superseded": []},
                    "procedural_memory":[]},
            })
        total_cases += len(stage_b)
        memory_timeline: list[dict[str, Any]] = []
        for ev in sorted_events:
            mem_exp = ev.get("预期记忆变化") or {}
            ref_acts = ev.get("参考动作") or []
            ref_ev_ids = [rid for a in ref_acts for rid in (a.get("引用证据") or [])]
            has_mem_activity = (
                bool(mem_exp.get("应写入"))
                or bool(mem_exp.get("禁止写入键"))
                or bool(mem_exp.get("回退后应生效"))
                or bool(ev.get("临时有效期至"))
                or bool(ref_ev_ids)
                or bool(ev.get("禁用证据"))
            )
            if has_mem_activity:
                snap = canon_snaps[ev["编号"]]
                memory_timeline.append(
                    {
                        "event_id": ev["编号"],
                        "event_type": ev["类型"],
                        "subline": ev["子线"],
                        "timestamp": ev["发生时刻"],
                        "memory_before": snap.记忆状态,
                        "temp_entries_before": snap.临时条目,
                        "write": mem_exp.get("应写入") or {},
                        "ttl_until": ev.get("临时有效期至"),
                        "rollback": mem_exp.get("回退后应生效") or {},
                        "forbidden_write": mem_exp.get("禁止写入键") or [],
                        "cited_evidence": ref_ev_ids,
                        "forbidden_evidence": ev.get("禁用证据") or [],
                        "explanation": ev.get("记忆解决说明")
                        or (ev.get("内容", {}).get("purpose", "") if isinstance(ev.get("内容"), dict) else ""),
                    }
                )
        tkt_count = sum(1 for e in hist_raw if e["类型"] in TICKET_EVENT_KINDS)
        session_summary, causal_chains, evolution_stages = _build_dynamic_overview_blocks(
            sorted_events, canon_snaps
        )
        dynamic_stream = {
            "story_id": uid,
            "story_name": st["名称"],
            "match_mode": pb["匹配方式"],
            "persona_summary": {**pb, "画像溯源": bind_res.get("画像溯源")},
            "planning_paths": st.get("规划路径") or [],
            "ticket_count": tkt_count,
            "history_count": len(hist_raw),
            "ticket_ratio": round(tkt_count / len(hist_raw), 4) if hist_raw else None,
            "story_overview": qc["story_overview"],
            "session_summary": session_summary,
            "causal_chains": causal_chains,
            "evolution_stages": evolution_stages,
            "memory_timeline": memory_timeline,
            "events": copy.deepcopy(sorted_events),
            "session_checks": [
                {**check, "候选任务": [TASK_METADATA[k][0] for k in case["candidate_tasks"]]}
                for check,case in zip(qc["sessions"],stage_b,strict=True)
            ],
            "session_cases": {c["session_event_id"]: c["case_id"] for c in stage_b},
        }

        gt_row = {
            "persona_id": uid,
            "partition": "Eval",
            "source_seed_id": pb["画像种子"],
            "storyline_track": "pure_intent" if not stage_a else "long_storyline",
            "degraded_to_intent": False,
            "e4_enabled": False,
            "noise_band": "low",
            "factor_paths": st.get("规划路径") or [],
            "matched_tasks": matched_tasks,
            "planned_tasks": item.get("规划任务", []),
            "active_storyline_modules": [],
            "profile": full_p,
            "dynamic_stream": dynamic_stream,
            "stage_a_events": stage_a,
            "stage_b_eval_cases": stage_b,
            "multi_point_snapshots": snaps,
            "final_gold_memory_state": copy.deepcopy(qc["final_state"]),
            "profile_consistency_passed": qc["profile_consistency_passed"],
            "profile_consistency_errors": qc["profile_consistency_errors"],
            "dynamic_qc_gate": qc,
        }
        semantic = gt_row["final_gold_memory_state"]["semantic_memory"]
        semantic["preferences"] = _studio_preferences(semantic["preferences"], uid, prior + [cur_ev])
        from src.pipeline.eval_direction import bind_story
        bind_story(gt_row,rule_engine)
        gt_rows.append(gt_row)

        # Agent-visible view (strip GT & hidden fields)
        agent_cases = [
            {
                "case_id": c["case_id"],
                "input_modality": c["input_modality"],
                "user_turn1": c["user_turn1"],
                "query_timestamp": c["query_timestamp"],
                "visible_history_ids": c["visible_history_ids"],
            }
            for c in stage_b
        ]
        agent_rows.append(
            {
                "persona_id": uid,
                "partition": "Eval",
                "stage_a_events": [_public_stage_a(e) for e in stage_a],
                "stage_b_eval_cases": agent_cases,
            }
        )
        user_plans.append(
            {
                "persona_id": uid,
                "storyline_name": st["名称"],
                "match_mode": pb["匹配方式"],
                "stage_a_count": len(stage_a),
                "stage_b_count": len(stage_b),
            }
        )

        if "运行关联" in item:
            from scripts.usage_demo import attach_demo
            attach_demo(gt_row, agent_rows[-1], user_plans[-1], copy.deepcopy(item["运行关联"]))

    # 门禁全部通过后才落盘。旧文件夹不再递归删除。
    for sub in ("agent_inputs","eval_ground_truth","read_only_env"):
        (target / sub).mkdir(parents=True,exist_ok=True)
    for rel in ("read_only_env/rag_rules.json", "read_only_env/user_packages.json", "resolved_config.json"):
        if (REF_RUN / rel).exists():
            shutil.copy2(REF_RUN / rel, target / rel)
    (target / "eval_ground_truth" / "Eval.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in gt_rows) + "\n", encoding="utf-8"
    )
    (target / "agent_inputs" / "Eval.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in agent_rows) + "\n", encoding="utf-8"
    )
    (target / "session_inputs.jsonl").write_text(
        "".join(json.dumps(r,ensure_ascii=False)+"\n" for r in isolated_inputs),encoding="utf8"
    )
    (target / "user_plans.json").write_text(
        json.dumps(user_plans, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    avg_tkt = round(sum(tkt_ratios) / len(tkt_ratios), 4) if tkt_ratios else 0.0
    total_det_errors = sum(int(q["total_errors"]) for q in qc_per_sample)
    batch_all_passed = all(bool(q["all_passed"]) for q in qc_per_sample)
    cases = [c for row in gt_rows for c in row["stage_b_eval_cases"]]
    def ratio(key,value):
        return sum(c[key] == value for c in cases) / len(cases)
    summary = {
        "run_id": run_id,
        "created_at_utc": now_iso,
        "dry_run": False,
        "all_passed": batch_all_passed,
        "total_users": len(gt_rows),
        "total_sessions": total_cases,
        "split_user_counts": {"Eval": len(gt_rows)},
        "avg_ticket_ratio": avg_tkt,
        "actual_ratios": {
            "natural_language_ratio": ratio("input_modality","natural_language"),
            "semi_structured_3gpp_opt1_ratio": ratio("input_modality","semi_structured_3gpp_opt1"),
            "structured_ratio": ratio("input_modality","structured_ue_draft"),
            "requires_memory_ratio": ratio("requires_memory",True),
            "positive_ratio": ratio("polarity","positive"),
            "composite_ratio": ratio("is_composite",True),
        },
        "unmapped_sessions": sum(not c["candidate_tasks"] for c in cases),
        "covered_modes_count": len({c["input_modality"] for c in cases}),
        "deterministic_errors": total_det_errors,
        "reload_isolation_errors": 0,
    }
    (target / "run_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (target / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "4.0",
                "run_id": run_id,
                "created_at_utc": now_iso,
                "seed": 42,
                "summary": summary,
                "note": "动态评测新架构 5 样本试产测试批（因子树递归路由 + 六维画像匹配/合成 + 独立证据充分性审核 + 真实发布门禁）",
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (target / "qc_report.json").write_text(
        json.dumps(
            {
                "all_passed": batch_all_passed,
                "deterministic_errors": total_det_errors,
                "per_sample_gates": qc_per_sample,
                "three_granularity": {
                    "granularity_1_dimensions": {"matrix": []},
                    "granularity_2_sessions": {"actual_ratios": summary["actual_ratios"], "target_ratios": {}},
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    logger.info("Published %s to %s (avg_ticket_ratio=%.1f%%)", run_id, target, avg_tkt * 100)
    return target


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    publish_batch5_to_studio()
