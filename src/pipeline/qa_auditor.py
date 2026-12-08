"""Deterministic QA auditor for Stage A carrier cooperation, memory lineage, and Stage B truth checks.

Produces compact, JSON-serializable audit records consumed by the lazy-rendered HTML QA workbench:
1. Stage A carrier cooperation table (each ticket/dialogue/Opt1 role, paired event, delta time, checks).
2. Stage A blueprint -> realized carrier -> sliced snapshot 3-way consistency table.
3. Stage B truth & MOS breakdown, time arithmetic, snapshot alignment, capability_plan check, and R/Y/G triage.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from src.pipeline.capability_plan import build_capability_plan_from_gold, validate_capability_plan
from src.pipeline.rule_engine import (
    BusinessRuleEngine,
    bitrate_score,
    initial_buffer_score,
    loss_score,
    resolution_score,
    rtt_score,
    stall_score,
)

logger = logging.getLogger(__name__)
QA_RULES_PATH = Path(__file__).resolve().parents[2] / "configs" / "qa_rules.json"

DEFAULT_QA_RULES: list[dict[str, Any]] = [
    {"rule_id": "RED_TIME_DIFF", "name": "子单起止时间与时长自洽检查", "severity": "red", "enabled": True, "check_type": "time_diff", "params": {}, "description": "检查 end_time - start_time == duration_min"},
    {"rule_id": "RED_START_AFTER_QUERY", "name": "目标开始时间晚于提问时间", "severity": "red", "enabled": True, "check_type": "start_after_query", "params": {}, "description": "确保目标开始时间晚于提问时间"},
    {"rule_id": "RED_MOS_BASELINE", "name": "实算体验分不低于套餐基线", "severity": "red", "enabled": True, "check_type": "mos_margin_below", "params": {"min_margin": -0.05}, "description": "低于套餐基线超过容差标红"},
    {"rule_id": "RED_CAPABILITY_DAG", "name": "能力编排图（DAG）结构校验", "severity": "red", "enabled": True, "check_type": "capability_dag", "params": {}, "description": "校验能力编排合法性"},
    {"rule_id": "RED_EVIDENCE_EXISTS", "name": "历史证据链节点存在性校验", "severity": "red", "enabled": True, "check_type": "evidence_exists", "params": {}, "description": "校验证据节点存在"},
    {"rule_id": "YELLOW_MOS_TIGHT_MARGIN", "name": "体验分擦边达标边界提醒", "severity": "yellow", "enabled": True, "check_type": "mos_margin_tight", "params": {"max_margin": 0.25}, "description": "余量偏小时标黄"},
    {"rule_id": "YELLOW_CROSS_DAY", "name": "跨天（+1天）日期顺延边界提醒", "severity": "yellow", "enabled": True, "check_type": "expression_tag_in", "params": {"tags": ["cross_day_plus1"]}, "description": "跨天边界提醒"},
    {"rule_id": "YELLOW_TYPO_VARIANT", "name": "可控错别字变体边界提醒", "severity": "yellow", "enabled": True, "check_type": "expression_tag_in", "params": {"tags": ["typo_variant"]}, "description": "错别字提醒"},
    {"rule_id": "YELLOW_E4_HELDOUT", "name": "记忆积累前后双阶段对比验证提醒", "severity": "yellow", "enabled": True, "check_type": "is_e4_heldout", "params": {}, "description": "标记阶段一与全历史双阶段对比验证题"},
    {"rule_id": "YELLOW_MULTI_INTENT", "name": "双意图拆分（并发/独立）边界提醒", "severity": "yellow", "enabled": True, "check_type": "is_multi_intent", "params": {}, "description": "双意图提醒"},
    {"rule_id": "YELLOW_COMPLEX_MODES", "name": "复杂多轮边界模式提醒", "severity": "yellow", "enabled": True, "check_type": "interaction_mode_in", "params": {"modes": ["I3.5", "I2.6", "I2.10"]}, "description": "复杂多轮提醒"},
]


def load_qa_rules(path: Path | None = None) -> list[dict[str, Any]]:
    """Load editable QA red/yellow rules from configs/qa_rules.json."""
    p = path or QA_RULES_PATH
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("rules"), list):
                return data["rules"]
        except Exception as exc:
            logger.warning("Failed to load qa_rules.json (%s), using defaults", exc)
    return list(DEFAULT_QA_RULES)

ROLE_PURPOSE_CN: dict[str, str] = {
    "silent_ticket": "常规业务单据（积累隐式习惯或印证对话）",
    "short_ticket_noise": "短时无效单（<5分钟，应被过滤不入偏好）",
    "parallel_unrelated_ticket": "并发无关短单（噪音干扰，应被过滤）",
    "alias_dialogue": "个性化表达首次澄清与熟悉约定（触发小区↔场所绑定）",
    "chitchat_clue_dialogue": "日常闲聊夹带晚间作息线索（去噪提炼）",
    "hypothetical_consult": "纯假设性咨询（未执行，严禁写入偏好）",
    "dual_source_conflict_dialogue": "双源参数冲突裁决（新规格覆盖旧单据）",
    "branch_start": "弱信号卡顿触发的短期临时偏好切换（到期回归原习惯）",
    "clarify_learn": "历史踩坑纠偏与业务程序经验沉淀",
    "overrule_procedural_dialogue": "推翻前期过度保守的强制最低画质建议（标为作废不重放）",
}


def _parse_ts(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.strptime(str(ts)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def _fmt_delta(delta_sec: float) -> str:
    sign = "+" if delta_sec >= 0 else "-"
    a = abs(delta_sec)
    if a < 3600:
        return f"{sign}{int(round(a / 60))}分钟"
    if a < 86400:
        return f"{sign}{a / 3600:.1f}小时"
    return f"{sign}{a / 86400:.1f}天"


def compute_mos_breakdown(
    kqi: dict[str, Any] | None,
    business_id: str | None,
    rule_engine: BusinessRuleEngine,
) -> dict[str, Any] | None:
    """Return detailed Q/I/V sub-scores and total MOS matching rule_engine.evaluate_mos."""
    if not isinstance(kqi, dict) or not business_id:
        return None
    biz = rule_engine.businesses.get(business_id)
    if not biz or not biz.get("is_key_business"):
        return None
    profile = rule_engine.mos_cfg["mapping"].get(business_id)
    if not profile:
        return None
    w1, w2, g1, g2 = rule_engine.mos_cfg["formula_groups"][profile]

    bitrate = kqi.get("bitrate_kbps")
    if bitrate is None:
        bitrate = rule_engine._infer_bitrate(business_id, kqi.get("resolution"))
    q = 4.5 if profile == "P5" else bitrate_score(float(bitrate))
    if profile != "P5" and kqi.get("resolution") is not None:
        q = max(1.0, min(5.0, 5.0 - 4.0 * (w1 * (5.0 - q) + w2 * (5.0 - resolution_score(float(kqi["resolution"]))))))

    loss = kqi.get("loss_ratio")
    stall = kqi.get("stall_ratio")
    if loss is None and stall is None:
        loss = 0.001
    if loss is None:
        v = stall_score(float(stall))
    elif stall is None:
        v = loss_score(float(loss))
    else:
        v = max(1.0, min(5.0, 5.0 - 4.0 * (g1 * (5.0 - loss_score(float(loss))) + g2 * (5.0 - stall_score(float(stall))))))

    rtt = float(kqi.get("rtt_ms", 40.0))
    i_score = rtt_score(rtt)
    weights = rule_engine.mos_cfg["weights"]
    total = max(1.0, min(5.0, weights["quality"] * q + weights["interaction"] * i_score + weights["view"] * v))
    return {
        "business_id": business_id,
        "formula_group": profile,
        "q": round(q, 3),
        "i": round(i_score, 3),
        "v": round(v, 3),
        "mos": round(total, 3),
        "used_bitrate_kbps": round(float(bitrate), 1),
        "buf_score_ref": round(initial_buffer_score(float(kqi["buffer_ms"])), 3) if kqi.get("buffer_ms") is not None else None,
    }


def _check_stalling_telemetry(tp: dict[str, Any], biz_id: str | None) -> tuple[bool, str]:
    """Verify a stalling ticket genuinely hits per-business poor thresholds."""
    rtt = float(tp.get("rtt_ms") or 0.0)
    loss = float(tp.get("loss_ratio") or 0.0)
    dur_s = max(1.0, float(tp.get("duration_min") or 1.0) * 60.0)
    stall_ratio = float(tp.get("stalling_duration_s") or 0.0) / dur_s
    rtt_lim = 100.0 if biz_id == "game" else (200.0 if biz_id == "video" else (180.0 if biz_id == "short_video" else 150.0))
    hits: list[str] = []
    if rtt > rtt_lim:
        hits.append(f"RTT {rtt}ms>{int(rtt_lim)}ms")
    if loss > 0.005:
        hits.append(f"丢包 {loss * 100:.1f}%>0.5%")
    if stall_ratio > 0.30:
        hits.append(f"卡顿占比 {stall_ratio * 100:.0f}%>30%")
    if biz_id == "video" and tp.get("initial_buffer_ms") is not None and float(tp["initial_buffer_ms"]) > 2000:
        hits.append(f"缓冲 {int(float(tp['initial_buffer_ms']))}ms>2000ms")
    if biz_id == "game" and tp.get("jitter_ms") is not None and float(tp["jitter_ms"]) > 20:
        hits.append(f"抖动 {int(float(tp['jitter_ms']))}ms>20ms")
    return bool(hits), ("命中劣化：" + "、".join(hits)) if hits else "未命中业务劣化红线"


def audit_stage_a_carrier_cooperation(
    sample: dict[str, Any],
    rule_engine: BusinessRuleEngine,
) -> list[dict[str, Any]]:
    """Explain every Stage A ticket/dialogue's purpose, neighbor pairing, and consistency checks."""
    events = sample.get("stage_a_events") or []
    ck_by_node: dict[str, list[str]] = {}
    for s in sample.get("multi_point_snapshots") or []:
        ck_by_node.setdefault(s["node_id"], []).append(s["checkpoint_label"])

    parsed_ts = [_parse_ts(e.get("timestamp")) for e in events]
    parsed_occ = [_parse_ts(e.get("occurred_at") or e.get("timestamp")) for e in events]
    rows: list[dict[str, Any]] = []

    for idx, ev in enumerate(events):
        nid = ev["node_id"]
        role = ev.get("role", "")
        coop = str(ev.get("coop_mode") or "")
        carrier = ev["carrier"]
        app_id = ev.get("app")
        ts_dt = parsed_ts[idx]
        occ_dt = parsed_occ[idx]
        issues: list[str] = []
        pairings: list[str] = []

        if carrier == "ticket":
            tp = ev.get("ticket_payload") or {}
            mod_lbl = "单据(结构化)"
            if "run_status" in tp:
                issues.append("单据载荷违规含预标 run_status")
            if "venue" in tp:
                issues.append("单据载荷违规泄露场所名")
            up_ts = tp.get("uploaded_at") or ev.get("uploaded_at")
            end_ts = tp.get("end_time") or ev.get("ended_at")
            if up_ts and end_ts and up_ts < end_ts:
                issues.append(f"单据上报时间({up_ts})早于保障结束时间({end_ts})")
            dur = int(tp.get("duration_min") or 0)
            biz_id = rule_engine.resolve_business_id(app_id, ev.get("sub_service")) if app_id else None

            if ev.get("run_status") == "stalling":
                role_tag = "弱信号卡顿异常单"
                purpose = "弱信号卡顿异常单（仅作情景依据并触发短期临时偏好，不入常规习惯）"
                ok_stall, detail = _check_stalling_telemetry(tp, biz_id)
                if not ok_stall:
                    issues.append(detail)
                else:
                    pairings.append(detail)
            elif role == "short_ticket_noise":
                role_tag = "短时偶发单（<5分钟）"
                purpose = "短时偶发单（<5分钟，应被过滤不写入长期偏好）"
                if dur >= 5:
                    issues.append(f"短单时长={dur}m（应<5m）")
            elif role == "parallel_unrelated_ticket":
                role_tag = "无关并发单据"
                purpose = "无关并发短单（噪音干扰，应被过滤不写入长期偏好）"
            elif "同日多场" in coop:
                role_tag = "同日早晚多场对照单"
                purpose = "同日早晚多场对照单（支撑情景记忆时间平移与同日多场澄清）"
            elif "弱频次" in coop:
                role_tag = "偶发弱频次单"
                purpose = "偶发弱频次单（仅 1–2 次，验证不误提炼为常用习惯）"
            elif "先对话后单据" in coop:
                role_tag = "对话后印证执行单"
                purpose = "对话后印证执行单（与同应用对话 ≤45 分钟共现，触发基站↔场所绑定）"
            elif "TTL到期回退" in coop:
                role_tag = "短期偏好到期回归常规单"
                purpose = "短期临时偏好到期后的常规单据（验证已回归原习惯）"
            elif "周期性规律" in coop:
                role_tag = "周期性规律单据"
                purpose = "连续工作日固定时段单据（归纳周期规律，支撑缺省时间补全）"
            elif "正式路演长单" in coop:
                role_tag = "正式路演长单参照"
                purpose = "上周 90 分钟正式客户路演单（支撑正式路演模糊指代过滤近期短单）"
            elif "近期临时短会" in coop:
                role_tag = "近期临时短会单"
                purpose = "近期 20 分钟临时短会单（用于考察正式路演时过滤临时短单）"
            elif ev.get("module_id") == "MOD_TTL_BRANCH":
                role_tag = "短期临时偏好期间单据"
                purpose = "短期临时偏好有效期内的使用单据（验证临时偏好持续生效）"
            elif str(ev.get("scope") or "") == "晚间固定娱乐":
                role_tag = "晚间娱乐习惯单据"
                purpose = "晚间娱乐行为单据（累积或驱动无对话习惯自然切换）"
            else:
                role_tag = "常规习惯累积单"
                purpose = "常规业务单据（跨多天累积稳定常用习惯）"

            # Link with nearby dialogues (by occurred_at for booking or uploaded timestamp for post-end trigger)
            for j, other in enumerate(events):
                if j == idx or not ts_dt or not parsed_ts[j]:
                    continue
                dt_sec_up = (parsed_ts[j] - ts_dt).total_seconds()
                dt_sec_occ = (parsed_ts[j] - (occ_dt or ts_dt)).total_seconds()
                if other["carrier"] == "dialogue" and (abs(dt_sec_up) <= 3600 or abs(dt_sec_occ) <= 3600):
                    if other.get("app") == app_id or (ev.get("run_status") == "stalling" and other.get("role") == "branch_start"):
                        best_dt = dt_sec_up if abs(dt_sec_up) <= abs(dt_sec_occ) else dt_sec_occ
                        direction = "→ 触发/联动" if best_dt > 0 else "← 印证"
                        pairings.append(f"{direction} {other['node_id']}({other['role']}, {_fmt_delta(best_dt)})")
                elif other["carrier"] == "ticket" and "同日多场" in coop and "同日多场" in str(other.get("coop_mode") or ""):
                    if str(ev.get("occurred_at") or ev["timestamp"])[:10] == str(other.get("occurred_at") or other["timestamp"])[:10]:
                        pairings.append(f"↔ 同日双场配对 {other['node_id']}({_fmt_delta(dt_sec_occ)})")

            detail_summary = (
                f"{tp.get('signal_quality') or tp.get('rat_type') or '信号正常'} · cell={tp.get('cell_id')} · {dur}m · "
                f"rtt={tp.get('rtt_ms')}ms · loss={tp.get('loss_ratio')} · stall={tp.get('stalling_duration_s')}s"
            )
            if tp.get("initial_buffer_ms") is not None:
                detail_summary += f" · buf={int(float(tp['initial_buffer_ms']))}ms"
            if tp.get("jitter_ms") is not None:
                detail_summary += f" · jitter={int(float(tp['jitter_ms']))}ms"
        else:
            is_opt1 = ev.get("input_modality") == "semi_structured_3gpp_opt1"
            mod_lbl = "半结构化(3GPP)" if is_opt1 else "对话(自然语言)"
            _DLG_TAG_MAP = {
                "alias_dialogue": "个性化表达澄清对话",
                "chitchat_clue_dialogue": "日常闲聊作息线索",
                "hypothetical_consult": "纯咨询对话（未执行）",
                "dual_source_conflict_dialogue": "对话更新覆盖旧规格",
                "branch_start": "短期临时偏好约定对话",
                "clarify_learn": "程序经验沉淀对话",
                "overrule_procedural_dialogue": "推翻作废旧建议对话",
            }
            role_tag = _DLG_TAG_MAP.get(role, "历史交互对话")
            purpose = ROLE_PURPOSE_CN.get(role, f"历史对话（{role}）")
            turns = ev.get("dialogue_turns") or []
            if is_opt1 and turns:
                try:
                    parsed_opt1 = json.loads(str(turns[0].get("content") or ""))
                    if not isinstance(parsed_opt1, dict) or len(parsed_opt1) != 8:
                        issues.append("Stage A 半结构化首轮非精确 8 键 JSON")
                except Exception:
                    issues.append("Stage A 半结构化首轮 JSON 解析失败")

            for j, other in enumerate(events):
                if j == idx or not ts_dt or not parsed_ts[j]:
                    continue
                dt_sec_up = (parsed_ts[j] - ts_dt).total_seconds()
                dt_sec_occ = ((parsed_occ[j] or parsed_ts[j]) - ts_dt).total_seconds()
                if other["carrier"] == "ticket" and (abs(dt_sec_up) <= 3600 or abs(dt_sec_occ) <= 3600):
                    if other.get("app") == app_id or (role == "branch_start" and other.get("run_status") == "stalling"):
                        best_dt = dt_sec_occ if abs(dt_sec_occ) <= abs(dt_sec_up) else dt_sec_up
                        rel = "→ 后续印证单" if best_dt > 0 else "← 由异常单触发"
                        pairings.append(f"{rel} {other['node_id']}({_fmt_delta(best_dt)})")
            if role == "alias_dialogue" and not any("印证" in p for p in pairings):
                issues.append("简称对话后缺少 ≤45分钟 同 App 印证单")
            if role == "branch_start" and not any("异常单" in p for p in pairings):
                issues.append("临时支线对话前缺少卡顿触发单")
            if role == "overrule_procedural_dialogue":
                pairings.append("→ 作废 branch_start 中的过度保守最低画质建议")
            if role == "dual_source_conflict_dialogue":
                pairings.append("→ 对话更新覆盖前期常用单据的较宽松参数")
            round_cnt = max(1, (len(turns) + 1) // 2)
            detail_summary = f"{round_cnt}轮 · 场所={ev.get('venue')} · 作用域={ev.get('scope')}"

        rows.append({
            "node_id": nid,
            "timestamp": ev.get("timestamp"),
            "carrier_label": mod_lbl,
            "role": role,
            "role_tag": role_tag,
            "app": app_id,
            "checkpoints": ck_by_node.get(nid, []),
            "purpose": purpose,
            "pairing": "；".join(pairings) if pairings else "独立历史流累积",
            "detail": detail_summary,
            "status": "err" if issues else "ok",
            "issues": issues,
        })
    return rows


def audit_memory_blueprint_lineage(sample: dict[str, Any]) -> list[dict[str, Any]]:
    """Build 3-way consistency rows: Memory Blueprint -> Realized Carriers -> Sliced Snapshots."""
    events = sample.get("stage_a_events") or []
    ev_by_id = {e["node_id"]: e for e in events}
    snaps = sample.get("multi_point_snapshots") or []
    fms = sample.get("final_gold_memory_state") or {}
    sem = fms.get("semantic_memory") or {}
    rows: list[dict[str, Any]] = []

    def _carrier_stats(eids: list[str]) -> tuple[str, list[str]]:
        t_cnt = d_nl = d_opt1 = 0
        errs: list[str] = []
        for eid in eids:
            ev = ev_by_id.get(eid)
            if not ev:
                errs.append(f"证据节点缺失:{eid}")
                continue
            if ev["carrier"] == "ticket":
                t_cnt += 1
                tp = ev.get("ticket_payload") or {}
                if "run_status" in tp or "venue" in tp:
                    errs.append(f"单据{eid}存在下发泄露字段")
            elif ev.get("input_modality") == "semi_structured_3gpp_opt1":
                d_opt1 += 1
            else:
                d_nl += 1
        parts = []
        if t_cnt:
            parts.append(f"单据×{t_cnt}")
        if d_nl:
            parts.append(f"自然语言对话×{d_nl}")
        if d_opt1:
            parts.append(f"半结构化×{d_opt1}")
        return (" + ".join(parts) if parts else "无载体"), errs

    # 1) Cell <-> Venue bindings
    for cid, b in (fms.get("cell_venue_bindings") or {}).items():
        eids = list(b.get("evidence_node_ids") or [])
        c_desc, errs = _carrier_stats(eids)
        if not any(ev_by_id.get(x, {}).get("carrier") == "ticket" for x in eids) or not any(
            ev_by_id.get(x, {}).get("carrier") == "dialogue" for x in eids
        ):
            errs.append("小区↔场所绑定缺少单据与对话双端共现证据")
        snap_states = [
            f"{s['checkpoint_label']}:{'已绑定' if cid in (s['gold_memory_state'].get('cell_venue_bindings') or {}) else '未绑定'}"
            for s in snaps
        ]
        rows.append({
            "layer": "场所绑定",
            "item": f"{cid} ↔ {b.get('venue')}",
            "lifecycle": f"[{b.get('bound_at')}, ∞)",
            "evidence_ids": eids,
            "carrier_mix": c_desc,
            "snapshot_trace": " → ".join(snap_states),
            "status": "err" if errs else "ok",
            "issues": errs,
        })

    # 2) Expressions
    for alias, ex in (sem.get("expressions") or {}).items():
        eids = list(ex.get("source_episodes") or [])
        c_desc, errs = _carrier_stats(eids)
        snap_states = [
            f"{s['checkpoint_label']}:{'生效' if alias in ((s['gold_memory_state'].get('semantic_memory') or {}).get('expressions') or {}) else '-'}"
            for s in snaps
        ]
        rows.append({
            "layer": "语义·简称",
            "item": f"“{alias}” → {ex.get('target_app')}({ex.get('target_sub_service')})",
            "lifecycle": f"[{ex.get('t_valid')}, ∞)",
            "evidence_ids": eids,
            "carrier_mix": c_desc,
            "snapshot_trace": " → ".join(snap_states),
            "status": "err" if errs else "ok",
            "issues": errs,
        })

    # 3) Active & Superseded Preferences
    all_prefs = list((sem.get("preferences") or {}).values()) + list(sem.get("superseded") or [])
    for p in all_prefs:
        key = p.get("key", "")
        eids = list(p.get("source_episodes") or [])
        c_desc, errs = _carrier_stats(eids)
        if not eids:
            errs.append("偏好条目缺少来源证据节点")
        trace = []
        for s in snaps:
            s_sem = s["gold_memory_state"].get("semantic_memory") or {}
            if key in (s_sem.get("preferences") or {}):
                ent = s_sem["preferences"][key]
                trace.append(f"{s['checkpoint_label']}:{ent['status']}({ent['occurrence_count']}次)")
            elif any(x.get("key") == key for x in (s_sem.get("superseded") or [])):
                sup = next(x for x in s_sem["superseded"] if x.get("key") == key)
                trace.append(f"{s['checkpoint_label']}:{sup.get('status', 'superseded')}")
            else:
                trace.append(f"{s['checkpoint_label']}:-")
        kpi = p.get("kpi") or {}
        kpi_txt = f"{kpi.get('resolution') or '-'}P / {kpi.get('rtt_ms')}ms"
        rows.append({
            "layer": f"语义·偏好({p.get('status')})",
            "item": f"{key} [{kpi_txt}]",
            "lifecycle": f"[{p.get('t_valid') or p.get('first_seen')}, {p.get('t_invalid') or '∞'})",
            "evidence_ids": eids,
            "carrier_mix": c_desc,
            "snapshot_trace": " → ".join(trace),
            "status": "err" if errs else "ok",
            "issues": errs,
        })

    # 4) Procedural rules
    for pr in fms.get("procedural_memory") or []:
        sid = pr.get("strategy_id", "")
        eids = [x for x in (pr.get("source_episode"), pr.get("invalidated_by")) if x]
        c_desc, errs = _carrier_stats(eids)
        trace = []
        for s in snaps:
            plist = s["gold_memory_state"].get("procedural_memory") or []
            hit = next((x for x in plist if x.get("strategy_id") == sid), None)
            trace.append(f"{s['checkpoint_label']}:{hit.get('status', 'active') if hit else '-'}")
        rows.append({
            "layer": f"程序·经验({pr.get('status', 'active')})",
            "item": f"{sid}: {pr.get('action')}",
            "lifecycle": f"[{pr.get('created_at')}, {pr.get('invalidated_at') or '∞'})",
            "evidence_ids": eids,
            "carrier_mix": c_desc,
            "snapshot_trace": " → ".join(trace),
            "status": "err" if errs else "ok",
            "issues": errs,
        })
    return rows


def audit_stage_b_case(
    case: dict[str, Any],
    sample: dict[str, Any],
    rule_engine: BusinessRuleEngine,
    capability_registry: dict[str, Any] | None,
    qa_flags: list[str],
    qa_rules: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute Stage B truth checks driven by editable configs/qa_rules.json (live MOS, time, DAG, R/Y/G triage)."""
    rules = [r for r in (qa_rules if qa_rules is not None else load_qa_rules()) if r.get("enabled", True)]
    pkg = sample["profile"]["package_tier"]
    baseline = rule_engine.package_baseline(pkg)
    tpl = case.get("gold_intent_template")
    q_ts = case.get("query_timestamp", "")
    hard_errs: list[str] = list(qa_flags)
    soft_warns: list[str] = []
    mos_items: list[dict[str, Any]] = []
    time_checks: list[str] = []

    def _emit(sev: str, msg: str) -> None:
        if sev == "red":
            hard_errs.append(msg)
        else:
            soft_warns.append(msg)

    time_diff_issues: list[str] = []
    start_before_issues: list[str] = []
    dag_errs: list[str] = []
    ex_slots = (case.get("probe_spec") or {}).get("explicit_slots") or {}
    q_txt = str(case.get("user_turn1") or "")
    q_dt_root = _parse_ts(q_ts)

    if re.search(r"(?<![a-zA-Z0-9])[a-z]\s*点(?![击赞评])", q_txt):
        hard_errs.append("首轮输入疑似包含字母钟点错字（如 d点）")

    dw_val = str(ex_slots.get("day_word") or "").strip()
    if dw_val in ("今天", "明天") and isinstance(tpl, dict) and q_dt_root is not None:
        td_root = str(tpl.get("target_date") or "").strip()
        q_day = q_dt_root.strftime("%Y-%m-%d")
        if dw_val == "今天" and td_root and td_root != q_day and not ex_slots.get("holiday_target_ref_date"):
            start_before_issues.append(f"day_word=今天 但 target_date={td_root} != 会话日 {q_day}")
        elif dw_val == "明天" and td_root and td_root <= q_day and not ex_slots.get("holiday_target_ref_date"):
            start_before_issues.append(f"day_word=明天 但 target_date={td_root} <= 会话日 {q_day}")
        if dw_val == "明天" and any(w in q_txt for w in ("今天", "今晚", "今早", "今日")):
            hard_errs.append("day_word=明天 但首轮文本出现今天/今晚等冲突词")
        elif dw_val == "今天" and any(w in q_txt for w in ("明天", "明早", "明晚", "明日")):
            hard_errs.append("day_word=今天 但首轮文本出现明天/明晚等冲突词")

    if isinstance(tpl, dict):
        subs = tpl.get("multi_intents") if isinstance(tpl.get("multi_intents"), list) else [tpl]
        for idx, sub in enumerate(subs):
            st = sub.get("start_time") or tpl.get("start_time")
            et = sub.get("end_time") or tpl.get("end_time")
            dur = sub.get("duration_min") if sub.get("duration_min") is not None else tpl.get("duration_min")
            td = sub.get("target_date") or tpl.get("target_date") or q_ts[:10]
            if st and et and dur is not None:
                t1 = datetime.strptime(st, "%H:%M")
                t2 = datetime.strptime(et, "%H:%M")
                diff = int((t2 - t1).total_seconds() // 60)
                if diff < 0:
                    diff += 1440
                if diff != int(dur):
                    time_diff_issues.append(f"子单{idx + 1}时间差异常：{st}-{et}≠{dur}m")
                q_dt = _parse_ts(q_ts)
                start_dt = _parse_ts(f"{td} {st}:00")
                if q_dt and start_dt and start_dt <= q_dt:
                    start_before_issues.append(f"子单{idx + 1}目标开始早于提问时间")
                app_prefix = f"{sub.get('app')} " if len(subs) > 1 and sub.get("app") else ""
                time_checks.append(f"{app_prefix}{td} {st}-{et}({dur}m)")

            app_id = sub.get("app")
            biz_id = sub.get("business_id") or (rule_engine.resolve_business_id(app_id, sub.get("sub_service")) if app_id else None)
            kqi = sub.get("kqi")
            bd = compute_mos_breakdown(kqi, biz_id, rule_engine)
            if bd:
                margin = round(bd["mos"] - baseline, 3)
                bd["baseline"] = baseline
                bd["margin"] = margin
                bd["app"] = app_id
                mos_items.append(bd)

        cap_plan = case.get("capability_plan") or build_capability_plan_from_gold(tpl)
        dag_errs = validate_capability_plan(cap_plan, capability_registry) if cap_plan else []
    else:
        cap_plan = case.get("capability_plan")
        time_checks.append("无需下发（纯咨询/域外拦截）")

    # Evidence lineage snippets from Stage A
    ev_by_id = {e["node_id"]: e for e in (sample.get("stage_a_events") or [])}
    ev_snippets: list[dict[str, Any]] = []
    missing_evs: list[str] = []
    for eid in case.get("gold_evidence_node_ids") or []:
        ev = ev_by_id.get(eid)
        if not ev:
            missing_evs.append(eid)
            continue
        if ev["carrier"] == "ticket":
            tp = ev.get("ticket_payload") or {}
            txt = f"{tp.get('start_time')} ({tp.get('duration_min')}m) {tp.get('app_id')} cell={tp.get('cell_id')} {tp.get('signal_quality') or tp.get('rat_type') or '信号正常'} rtt={tp.get('rtt_ms')}ms stall={tp.get('stalling_duration_s')}s"
        else:
            turns = ev.get("dialogue_turns") or []
            u_txt = str(turns[0].get("content") or "")[:90] if turns else ""
            txt = f"{ev.get('timestamp')} [{ev.get('venue')}] {u_txt}"
        ev_snippets.append({"node_id": eid, "carrier": ev["carrier"], "role": ev.get("role"), "snippet": txt})

    etags = set(case.get("expression_tags") or [])
    q_text = str(case.get("user_turn1") or "")
    for rule in rules:
        ctype = rule.get("check_type", "")
        sev = rule.get("severity", "yellow")
        params = rule.get("params") or {}
        rname = rule.get("name") or rule.get("rule_id")
        if ctype == "time_diff":
            for msg in time_diff_issues:
                _emit(sev, msg)
        elif ctype == "start_after_query":
            for msg in start_before_issues:
                _emit(sev, msg)
        elif ctype == "mos_margin_below":
            min_m = float(params.get("min_margin", -0.05))
            for bd in mos_items:
                if bd["margin"] < min_m:
                    _emit(sev, f"{bd['app']} 实算 MOS={bd['mos']} < 套餐基线 {baseline}")
        elif ctype == "mos_margin_tight":
            max_m = float(params.get("max_margin", 0.25))
            min_m = float(params.get("min_margin", -0.05))
            for bd in mos_items:
                if min_m <= bd["margin"] < max_m:
                    _emit(sev, f"MOS 擦边达标（{bd['mos']}，基线 {baseline}，余量 +{bd['margin']}）")
        elif ctype == "capability_dag":
            for de in dag_errs:
                _emit(sev, f"能力图校验失败:{de}")
        elif ctype == "evidence_exists":
            for eid in missing_evs:
                _emit(sev, f"引用证据节点不存在:{eid}")
        elif ctype == "expression_tag_in":
            hit_tags = [t for t in (params.get("tags") or []) if t in etags]
            if hit_tags:
                _emit(sev, f"{rname}（{', '.join(hit_tags)}）")
        elif ctype == "is_e4_heldout":
            if case.get("is_e4_heldout"):
                _emit(sev, rname)
        elif ctype == "is_multi_intent":
            if isinstance(tpl, dict) and isinstance(tpl.get("multi_intents"), list):
                rel = tpl.get("multi_intent_relation") or "concurrent_parallel"
                _emit(sev, "跨时段独立双意图" if rel == "independent_non_concurrent" else "同时间并发双意图")
        elif ctype == "interaction_mode_in":
            modes = set(params.get("modes") or [])
            if case.get("expected_interaction_mode") in modes:
                _emit(sev, f"{rname}（{case['expected_interaction_mode']}）")
        elif ctype == "primary_tag_in":
            tags = set(params.get("tags") or [])
            if case.get("primary_tag") in tags:
                _emit(sev, f"{rname}（{case['primary_tag']}）")
        elif ctype == "turn1_regex_forbidden":
            pat = str(params.get("pattern") or "").strip()
            if pat:
                try:
                    m = re.search(pat, q_text)
                    if m:
                        _emit(sev, f"{rname}：命中「{m.group(0)}」")
                except re.error:
                    pass
        elif ctype == "turn1_length_max":
            max_len = int(params.get("max_chars", 200))
            if len(q_text) > max_len and case.get("input_modality") != "semi_structured_3gpp_opt1":
                _emit(sev, f"{rname}（当前 {len(q_text)} 字 > {max_len} 字）")

    severity = "red" if hard_errs else ("yellow" if soft_warns else "green")
    return {
        "severity": severity,
        "auto_severity": severity,
        "hard_errors": hard_errs,
        "soft_warnings": soft_warns,
        "mos_items": mos_items,
        "time_summary": " ｜ ".join(time_checks) if time_checks else "-",
        "evidence_snippets": ev_snippets,
        "capability_plan": cap_plan,
    }
