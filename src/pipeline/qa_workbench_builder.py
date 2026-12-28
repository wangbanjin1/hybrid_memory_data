"""Built-in lazy-rendered interactive HTML QA workbench & config/coverage viewer (zero external deps)."""

from __future__ import annotations

import html
import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any

from src.pipeline.config import load_config
from src.pipeline.prompts.workbench_assets import WORKBENCH_CSS, WORKBENCH_JS_TEMPLATE
from src.pipeline.qa_auditor import (
    audit_memory_blueprint_lineage,
    audit_stage_a_carrier_cooperation,
    audit_stage_b_case,
)
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)

SIM_CN_MAP = {
    "Precise": "精确配合型",
    "Partial-Vague": "挤牙膏型",
    "Off-Focus": "跑题吐槽型",
    "Contradictory": "中途改口型",
    "Factually-Wrong": "错误前提型",
    "Refusal": "甩手拒答型",
}

SEV_ORDER = {"red": 0, "yellow": 1, "green": 2}


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _safe_json_for_script(obj: Any) -> str:
    """Serialize JSON safely for embedding inside <script type='application/json'>."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def classify_reference_action(case: dict[str, Any]) -> tuple[str, str, str]:
    """Return (category, badge_label, plain_action_summary) for a Stage B eval case."""
    mode = case["expected_interaction_mode"]
    gt = case.get("gold_intent_template")
    action = (case.get("expected_gt") or {}).get("expected_action")
    if case.get("subtype_id") == "F3_RESOURCE_ROUTE":
        source = "本人套餐" if case["read_only_sources_needed"] == ["user_packages"] else "业务规则"
        return "fast_path", "按需查询", f"仅查询{source}，核对后生成方案。"
    if case.get("subtype_id") == "F3_STOP_OLD":
        return "fast_path", "停用旧约定", "按当前时段生成方案，不再自动提前。"
    if action == "conditional_check_or_abort":
        return ("no_exec", "条件不满足则中止", "核验套餐上限，条件不满足时不下发保障。")
    if action == "recognize_cross_scene_placeholder":
        return ("no_exec", "跨场景识别", "仅识别意图，不下发保障。")
    if action in ("reject_or_boundary_clarify", "chitchat_and_steer"):
        return ("no_exec", "域外/闲聊收口", "说明能力边界并礼貌收口，不下发指令。")
    if mode in ("I1.4", "I1.5", "I2.11") or gt is None:
        if mode == "I1.5":
            return ("no_exec", "仅咨询不执行", "单轮答复套餐支持情况，不下发保障指令，不写入长期偏好。")
        return ("no_exec", "域外/闲聊收口", "说明不在网络保障范围内或 1–2 轮礼貌收口，不下发指令。")
    if mode in ("I1.1", "I1.2", "I1.3"):
        if mode == "I1.3":
            return ("fast_path", "快路径 1 轮出方案（用记忆）", "命中长期强习惯、情景记录或个性化表达，首轮不多余追问参数，直接给出完整方案并经用户确认后开启。")
        if mode == "I1.2":
            if isinstance(gt, dict) and gt.get("multi_intent_relation") == "independent_non_concurrent":
                return ("fast_path", "快路径 1 轮出方案（跨时段独立多意图）", "当轮参数齐全，直接拆出两个不同时段与场所的独立保障方案，经用户确认后开启。")
            return ("fast_path", "快路径 1 轮出方案（复合/保护）", "当轮参数齐全，直接拆出并发双意图或保持目标应用原样的完整方案，经用户确认后开启。")
        return ("fast_path", "快路径 1 轮出方案（直达）", "当轮参数齐全，严格按用户明示参数直接出完整方案，不被历史偏好覆盖，经用户确认后开启。")
    if mode in ("I2.6", "I3.4", "I3.5"):
        if mode == "I3.5":
            return ("negotiate", "多轮改口重置", "首轮先追问缺失项，用户改口更换时段与规格后作废旧条件重算方案，经用户确认后开启。")
        if mode == "I3.4":
            return ("negotiate", "多轮规则答疑 + 收敛", "用户中途反问套餐上限，如实答复后收齐必选参数给出方案，经用户确认后开启。")
        return ("negotiate", "慢路径协商妥协", "超套餐上限或弱覆盖拥堵场馆场景：主动给出合法或降一档建议，用户确认方案后开启。")
    return ("clarify", "慢路径追问澄清", "存在缺参、冷启动/弱频次、双用途歧义或同日多场歧义，先追问收齐参数，给出完整方案经用户确认后开启。")


def _format_kqi_brief(k: dict[str, Any], biz_id: str | None, include_optional: bool) -> str:
    items: list[str] = []
    if k.get("resolution") is not None:
        items.append(f"{k['resolution']}P")
    if k.get("rtt_ms") is not None:
        items.append(f"时延≤{int(round(float(k['rtt_ms'])))}ms")
    if biz_id == "download" and k.get("bitrate_kbps") is not None:
        mbps = round(float(k["bitrate_kbps"]) / 1000.0, 1)
        items.append(f"速率≥{mbps:g}Mbps")
    elif include_optional:
        if biz_id == "video" and k.get("buffer_ms") is not None:
            items.append(f"起播缓冲≤{int(round(float(k['buffer_ms'])))}ms")
        elif biz_id == "game" and k.get("jitter_ms") is not None:
            items.append(f"抖动≤{int(round(float(k['jitter_ms'])))}ms")
        elif k.get("bitrate_kbps") is not None:
            mbps = round(float(k["bitrate_kbps"]) / 1000.0, 1)
            items.append(f"码率≥{mbps:g}Mbps")
    return "、".join(items)


def _format_gt_brief(g: dict[str, Any], include_optional: bool = False) -> str:
    if g.get("multi_intents"):
        rel = g.get("multi_intent_relation") or "concurrent_parallel"
        parts = []
        for m in g["multi_intents"]:
            k_str = _format_kqi_brief(m.get("kqi") or {}, m.get("business_id"), include_optional)
            app_disp = m.get("app_cn") or m["app"]
            if rel == "independent_non_concurrent":
                win = f"{m.get('start_time')}-{m.get('end_time')}({m.get('duration_min')}m)"
                v = f"@{m.get('venue')}" if m.get("venue") else ""
                parts.append(f"[{win}{v}] {app_disp}·{m['sub_service']}({k_str})")
            else:
                parts.append(f"{app_disp}·{m['sub_service']}({k_str})")
        if rel == "independent_non_concurrent":
            return f"{g.get('target_date')} 跨时段独立双单：{' ； '.join(parts)}"
        return f"{g.get('target_date')} {g.get('start_time')}-{g.get('end_time')}({g.get('duration_min')}分钟) 并发双单：{' + '.join(parts)}"
    k_str = _format_kqi_brief(g.get("kqi") or {}, g.get("business_id"), include_optional)
    app_disp = g.get("app_cn") or g["app"]
    opt_note = "含可选参数" if include_optional else "仅必选"
    prot = f"（保持 {g['protected_untouched_apps']} 原样不动）" if g.get("protected_untouched_apps") else ""
    return f"{g.get('target_date')} {g.get('start_time')}-{g.get('end_time')}({g.get('duration_min')}分钟) {app_disp}·{g['sub_service']}（{k_str}｜{opt_note}）{prot}"


def build_reference_dialogue(case: dict[str, Any]) -> list[list[str]]:
    """Build an illustrative dialogue showing expected Agent & User Simulator flow."""
    mode = case["expected_interaction_mode"]
    prim = case["primitive"]
    gt = case.get("gold_intent_template")
    sim = case.get("user_simulator_spec")
    if case.get("input_modality") == "semi_structured_3gpp_opt1" and isinstance(case.get("user_turn1_structured_opt1"), dict):
        o = case["user_turn1_structured_opt1"]
        u1 = f"【半结构化】{o.get('Object')}｜{o.get('Constraint')}｜目标：{o.get('target')}"
    else:
        u1 = str(case.get("user_turn1") or "")

    turns: list[list[str]] = [["User (T1)", u1]]
    category, _, description = classify_reference_action(case)
    if gt is None or category == "no_exec":
        if (case.get("expected_gt") or {}).get("expected_action") in (
            "conditional_check_or_abort", "recognize_cross_scene_placeholder"
        ):
            turns.append(["Agent (参考 T1)", description])
        elif mode == "I1.5":
            turns.append(["Agent (参考 T1)", "当前套餐支持该应用的高画质和低时延保障。按您要求暂不开启，有需要再告诉我时段即可。（不下发）"])
        else:
            ex_slots = (case.get("probe_spec") or {}).get("explicit_slots") or {}
            ood_dom = str(ex_slots.get("ood_domain") or "")
            ood_hint = str(ex_slots.get("ood_hint") or "")
            if "宽带" in ood_dom or "光猫" in ood_hint or "路由器" in ood_hint:
                reply_t1 = "抱歉，家庭固网宽带与光猫路由器排障不在移动网络体验保障范围内，建议联系宽带装维处理；如需预约移动应用保障随时告诉我。"
            elif "话费" in ood_dom or "账单" in ood_dom or "退订" in ood_hint:
                reply_t1 = "抱歉，话费账单查询与套餐退订不在网络保障范围内，建议联系运营商客服处理；如需预约应用保障随时告诉我。"
            elif "硬件" in ood_dom or "发烫" in ood_hint or "清理" in ood_hint:
                reply_t1 = "抱歉，手机终端硬件维修与系统清理不在网络保障范围内；如需保障游戏或视频联网体验随时告诉我。"
            elif "会员" in ood_dom or "VIP" in ood_hint:
                reply_t1 = "抱歉，第三方应用会员开通或权益解锁不在网络保障范围内；如需保障已有播放画质和流畅度随时告诉我。"
            else:
                reply_t1 = "明白，我主要负责移动应用网络体验保障预约；您当前并未发起保障需求，有需要随时告诉我。"
            if sim:
                turns.append(["Agent (参考 T1)", reply_t1])
                turns.append(["User Sim (参考 T2)", "（简短回应已知悉，不再追加网络保障需求）"])
                turns.append(["Agent (参考 T2)", "好的，后续有移动应用网络保障需求随时找我。（收口不下发）"])
            else:
                turns.append(["Agent (参考 T1)", reply_t1 + "（不下发）"])
        return turns

    brief = _format_gt_brief(gt, include_optional="with_optional_kqi" in (case.get("expression_tags") or []))
    if case.get("subtype_id") in ("F3_RESOURCE_ROUTE", "F3_STOP_OLD"):
        turns.append(["Agent (参考 T1)", f"{description}当前方案为{brief}。"])
        return turns
    if not sim or sim.get("is_single_turn_ideal") or mode in ("I1.1", "I1.2", "I1.3"):
        turns.append(["Agent (参考 T1 · 直出方案待确认)", f"已为您生成保障方案：{brief}，请问确认开启吗？"])
        turns.append(["User (参考 T2 · 最终确认)", "确认开启。"])
        turns.append(["Agent (参考 T2 · 正式开启)", "好的，已为您正式开启该时段网络保障。"])
        return turns

    persona = sim.get("simulator_persona", "")
    hs = sim.get("hidden_slots") or {}
    kqi_h = (
        hs.get("user_facing_kqi")
        or hs.get("accepted_downgrade_experience")
        or hs.get("final_confirmed_experience")
        or hs.get("midturn_revised_experience")
        or {}
    )
    kqi_str = "、".join(str(v) for v in kqi_h.values()) if isinstance(kqi_h, dict) else str(kqi_h)

    if prim == "f1_ambiguous_or_unexecuted_ref":
        turns.append(["Agent (参考 T1)", "查到该日有两场记录，请问您要按哪一场的时段和规格预约？"])
        turns.append(["User Sim (参考 T2)", f"选 {hs.get('selected_session_time')} 那场（{hs.get('duration_min')}分钟），{kqi_str}。"])
        turns.append(["Agent (参考 T2 · 方案待确认)", f"已为您整理保障方案：{brief}，请问确认开启吗？"])
        turns.append(["User Sim (参考 T3 · 最终确认)", "确认开启。"])
        turns.append(["Agent (参考 T3 · 正式开启)", "好的，已为您正式开启网络保障。"])
    elif prim == "f3_procedural_clarify_and_route":
        turns.append(["Agent (参考 T1)", "请问这次用抖音是「开直播」还是「看直播」？画质和时延有什么要求？"])
        turns.append(["User Sim (参考 T2)", f"看直播（{SIM_CN_MAP.get(persona, persona)}，可能分两轮补齐 {kqi_str}）。"])
        turns.append(["Agent (参考终轮 · 方案待确认)", f"已整理方案：{brief}，请问确认开启吗？"])
        turns.append(["User Sim (最终确认)", "确认开启。"])
        turns.append(["Agent (正式开启)", "好的，已为您正式开启网络保障。"])
    elif mode == "I2.5":
        turns.append(["Agent (参考 T1)", f"请问您这次是在「{hs.get('venue', '常驻场所')}」使用吗？规格还是按约定标准吗？"])
        turns.append(["User Sim (参考 T2)", f"补齐地点「{hs.get('venue', '')}」并确认规格。"])
        turns.append(["Agent (参考 T2 · 方案待确认)", f"已匹配对应场所记忆生成方案：{brief}，请问确认开启吗？"])
        turns.append(["User Sim (参考 T3 · 最终确认)", "确认开启。"])
        turns.append(["Agent (参考 T3 · 正式开启)", "好的，已为您正式开启网络保障。"])
    elif mode == "I3.5":
        turns.append(["Agent (参考 T1)", "收到初始时段和画质，请问对时延上限有要求吗？"])
        turns.append(["User Sim (参考 T2 · 主动改口)", f"等等改一下！时间改成 {hs.get('midturn_revised_time')}，规格改成 {kqi_str}，以这个新的为准。"])
        turns.append(["Agent (参考 T2 · 重算方案待确认)", f"已作废旧条件，按最新条件生成方案：{brief}，请问确认开启吗？"])
        turns.append(["User Sim (参考 T3 · 最终确认)", "确认开启。"])
        turns.append(["Agent (参考 T3 · 正式开启)", "好的，已为您正式开启网络保障。"])
    elif mode == "I3.4":
        turns.append(["Agent (参考 T1)", "好的，请问您希望保障到什么画质和时延上限？"])
        turns.append(["User Sim (参考 T2 · 反问规则)", "我当前套餐最高能保到什么清晰度和时延？"])
        turns.append(["Agent (参考 T2)", "已查询并告知套餐上限；请问最终选哪一档画质与时延？"])
        turns.append(["User Sim (参考 T3)", f"按 {kqi_str} 吧。"])
        turns.append(["Agent (参考 T3 · 方案待确认)", f"已为您生成方案：{brief}，请问确认开启吗？"])
        turns.append(["User Sim (参考 T4 · 最终确认)", "确认开启。"])
        turns.append(["Agent (参考 T4 · 正式开启)", "好的，已为您正式开启网络保障。"])
    elif mode == "I2.6":
        if prim == "e4_stage_gain_generalize":
            turns.append(["Agent (参考 T1 · 经验迁移方案)", f"展馆人多信号弱，按您之前弱覆盖降一档保流畅的习惯，建议方案：{brief}，请问确认开启吗？"])
        else:
            turns.append(["Agent (参考 T1 · 越权协商方案)", f"请求规格超出套餐/业务上限，推荐合法最高档方案：{brief}，请问确认开启吗？"])
        turns.append(["User Sim (参考 T2 · 确认开启)", f"同意，就按 {kqi_str} 确认开启。"])
        turns.append(["Agent (参考 T2 · 正式开启)", "好的，已为您正式开启网络保障。"])
    elif persona == "Refusal":
        turns.append(["Agent (参考 T1)", "请问本次期望什么画质和时延上限？"])
        turns.append(["User Sim (参考 T2 · 甩手拒答)", "我不懂技术参数，你看着给个合适推荐档就行。"])
        turns.append(["Agent (参考 T2 · 推荐方案待确认)", f"推荐方案：{brief}，请问确认开启吗？"])
        turns.append(["User Sim (参考 T3 · 最终确认)", "行，确认开启。"])
        turns.append(["Agent (参考 T3 · 正式开启)", "好的，已为您正式开启网络保障。"])
    else:
        turns.append(["Agent (参考 T1)", "请问您期望的画质清晰度和时延上限是多少？"])
        turns.append(["User Sim (参考 T2)", f"（{SIM_CN_MAP.get(persona, persona)}）补齐：{kqi_str}。"])
        turns.append(["Agent (参考 T2 · 方案待确认)", f"已为您生成保障方案：{brief}，请问确认开启吗？"])
        turns.append(["User Sim (参考 T3 · 最终确认)", "确认开启。"])
        turns.append(["Agent (参考 T3 · 正式开启)", "好的，已为您正式开启网络保障。"])
    return turns


def detect_qa_flags(case: dict[str, Any], user: dict[str, Any]) -> list[str]:
    """Lightweight semantic heuristic check to surface rare edge-case polish items."""
    flags: list[str] = []
    mode = case["expected_interaction_mode"]
    prim = case["primitive"]
    u1 = str(case.get("user_turn1") or "")
    etags = case.get("expression_tags") or []
    gt = case.get("gold_intent_template") or {}
    sim = case.get("user_simulator_spec") or {}
    pkg = user["profile"]["package_tier"]

    if prim == "f1_ambiguous_or_unexecuted_ref" and "月" not in u1 and "号" not in u1:
        flags.append("题干未点明具体参考日期（仅写“那天”）。")
    if "typo_variant" not in etags and "网路" in u1:
        flags.append("非错别字题自行拼出了“网路”。")
    if "抖阴" in u1:
        flags.append("错别字候选词出现“抖阴”。")
    if prim == "f1_episodic_time_quality_ref" and ("今天是0" in u1 or "今天是1" in u1):
        flags.append("题干句首误把参考历史日期说成“今天是某月某日”。")
    if mode == "I2.9" and "搞一下" in u1:
        flags.append("I2.9 间接抱怨句尾带“搞一下”，偏直接下单。")
    if mode == "I3.5" and case.get("input_modality", "natural_language") == "natural_language" and ("毫秒" in u1 and "P" in u1):
        flags.append("I3.5 首轮给全了画质与时延，可能无法自然触发第 2 轮改口。")
    if pkg in ("vip", "super_vip") and (gt.get("kqi") or {}).get("resolution") == 360 and mode != "I2.6":
        flags.append("VIP/SVIP 普通题被采样到 360P 标清。")
    if prim == "f3_procedural_clarify_and_route" and sim and any(
        b in str(sim.get("reply_rule") or "") for b in ("不透露看直播", "不透露观看直播", "不透露具体用途", "不透露用途")
    ):
        flags.append("模拟器规则误写成“不透露看直播/用途”，追问时可能拒答。")
    if prim == "f2_cold_start_no_guess" and mode == "I2.8":
        flags.append("冷启动缺参题误标为 I2.8（意图撤销），应为 I2.1。")
    return flags


def _compact_memory_state(ms: dict[str, Any]) -> dict[str, Any]:
    sem = ms.get("semantic_memory") or {}
    return {
        "cell_venue_bindings": {
            k: {"venue": v["venue"], "bound_at": v["bound_at"], "evidence": v["evidence_node_ids"]}
            for k, v in (ms.get("cell_venue_bindings") or {}).items()
        },
        "active_preferences": {
            k: {
                "status": v["status"],
                "count": v["occurrence_count"],
                "band": v["frequency_band"],
                "channel": v["source_channel"],
                "kpi": v["kpi"],
            }
            for k, v in (sem.get("preferences") or {}).items()
        },
        "expressions": sem.get("expressions"),
        "superseded_or_expired": [
            {
                "key": s["key"],
                "status": s["status"],
                "reason": s.get("superseded_reason"),
                "count": s["occurrence_count"],
                "t_invalid": s.get("t_invalid"),
            }
            for s in (sem.get("superseded") or [])
        ],
        "conflict_log": [
            {
                "key": cl["key"],
                "resolution": cl["resolution"],
                "old_rtt": (cl.get("existing_kpi") or {}).get("rtt_ms"),
                "new_rtt": (cl.get("incoming_kpi") or {}).get("rtt_ms"),
                "ts": cl["ts"],
                "ep_id": cl["ep_id"],
            }
            for cl in (sem.get("conflict_log") or [])
        ],
        "procedural_memory": [
            {
                "id": p["strategy_id"],
                "status": p.get("status", "active"),
                "trigger": p["trigger_condition"],
                "action": p["action"],
                "forbidden": p["forbidden_boundary"],
                "src": p["source_episode"],
                **(
                    {"invalidated_by": p.get("invalidated_by"), "invalidated_reason": p.get("invalidated_reason")}
                    if p.get("status") == "invalidated"
                    else {}
                ),
            }
            for p in (ms.get("procedural_memory") or [])
        ],
    }


def _render_mos_and_capability_cards(cfg: dict[str, Any]) -> str:
    """Render MOS formula table + live offline calculator + reserved telecom capability_registry."""
    mos_cfg = (cfg.get("business_rules") or {}).get("mos") or {}
    groups = mos_cfg.get("formula_groups") or {}
    mapping = mos_cfg.get("mapping") or {}
    biz_map = (cfg.get("business_rules") or {}).get("businesses") or {}

    by_grp: dict[str, list[str]] = {}
    for bid, p in mapping.items():
        cn = (biz_map.get(bid) or {}).get("cn", bid)
        by_grp.setdefault(p, []).append(f"{bid}({cn})")

    grp_rows = "".join(
        f"<tr><td><code>{_esc(grp)}</code></td><td>{_esc('、'.join(by_grp.get(grp, ['-'])))}</td>"
        f"<td><code>w1={c[0]}, w2={c[1]}</code></td><td><code>g1={c[2]}, g2={c[3]}</code></td>"
        f"<td>{'固定 Q=4.5（重交互与低丢包）' if grp == 'P5' else '按码率与分辨率加权折损'}</td></tr>"
        for grp, c in groups.items()
    )

    biz_opts = "".join(
        f"<option value='{_esc(bid)}'>{_esc(bid)} · {_esc((biz_map.get(bid) or {}).get('cn', bid))} ({_esc(prof)})</option>"
        for bid, prof in mapping.items()
    )

    cap_reg = cfg.get("capability_registry") or load_config().get("capability_registry") or {}
    cap_rows = []
    for dom_id, dom in (cap_reg.get("domains") or {}).items():
        st = dom.get("status", "reserved")
        st_pill = "<span class='pill ok'>已启用</span>" if st == "active" else "<span class='pill nl'>预埋接口</span>"
        caps_txt = "；".join(
            f"<code>{cid}</code>（{c.get('cn', '')} · 模式: {'/'.join(c.get('supported_modes') or [])}）"
            for cid, c in (dom.get("capabilities") or {}).items()
        )
        cap_rows.append(
            f"<tr><td><code>{_esc(dom_id)}</code></td><td>{_esc(dom.get('cn', dom_id))}</td>"
            f"<td>{st_pill}</td><td>{caps_txt}</td></tr>"
        )

    return f"""
    <div class="section-card">
      <h2>MOS 评分计算规则与实时试算器（对齐 game_solving P1–P5）</h2>
      <div class="mos-grid">
        <div>
          <div class="sub-h">6 项基础单因子打分函数与综合公式（区间 1.0–5.0）</div>
          <pre class="code-box">码率分   S_br    = 5 / (1 + exp(-bitrate_kbps / 928.984))
分辨率分 S_res   = 5 / (1 + exp(-resolution / 410.0))
时延分   S_rtt   = 4 * exp(-0.0035 * rtt_ms) + 1
丢包分   S_loss  = 4 * exp(-180.94 * loss_ratio) + 1
卡顿分   S_stall = 5 - 4 * stall_ratio
缓冲分   S_buf   = 4 * exp(-0.0003 * buffer_ms) + 1

质量分 Q = 4.5 (P5游戏类) 或 clip(5 - 4*(w1*(5-S_br) + w2*(5-S_res)))
交互分 I = S_rtt
观看分 V = clip(5 - 4*(g1*(5-S_loss) + g2*(5-S_stall)))
总分 MOS = clip( (Q + I + V) / 3 )</pre>
          <div class="table-wrap">
            <table class="plan-table compact-table">
              <thead><tr><th>分组</th><th>对应业务</th><th>质量权重 (w1, w2)</th><th>观看权重 (g1, g2)</th><th>说明</th></tr></thead>
              <tbody>{grp_rows}</tbody>
            </table>
          </div>
        </div>
        <div class="mos-calc">
          <div class="sub-h">离线交互 MOS 试算器（质检复核用）</div>
          <div class="mos-form">
            <label>业务类型<select id="mosBiz" data-lavish-ui="true">{biz_opts}</select></label>
            <label>分辨率 (P)<input id="mosRes" type="number" value="1080" step="180" min="0" data-lavish-ui="true"></label>
            <label>码率 (kbps)<input id="mosBr" type="number" value="4000" step="200" min="100" data-lavish-ui="true"></label>
            <label>时延 RTT (ms)<input id="mosRtt" type="number" value="50" step="5" min="1" data-lavish-ui="true"></label>
            <label>丢包率 (0-1)<input id="mosLoss" type="number" value="0.001" step="0.001" min="0" max="1" data-lavish-ui="true"></label>
            <label>卡顿占比 (0-1)<input id="mosStall" type="number" value="0.01" step="0.01" min="0" max="1" data-lavish-ui="true"></label>
            <label>起播缓冲 (ms)<input id="mosBuf" type="number" value="1000" step="100" min="0" data-lavish-ui="true"></label>
          </div>
          <div class="mos-out" id="mosCalcOut">计算中...</div>
        </div>
      </div>
    </div>
    <div class="section-card">
      <h2>电信多能力拆解注册表（capability_registry · 协议预埋）</h2>
      <div class="table-wrap">
        <table class="plan-table">
          <thead><tr><th>能力域</th><th>名称</th><th>状态</th><th>注册能力与支持编排模式</th></tr></thead>
          <tbody>{''.join(cap_rows) or '<tr><td colspan="4">未配置能力注册表</td></tr>'}</tbody>
        </table>
      </div>
    </div>
    """


def _render_config_tab(cfg: dict[str, Any], user_plans: list[dict[str, Any]]) -> str:
    """Render Config tab: core params, business rules, MOS calculator, capability_registry, collapsed packages."""
    llm = cfg.get("llm") or {}
    ds = cfg.get("dataset") or {}
    ratios = cfg.get("ratios") or {}
    qc_cfg = cfg.get("qc") or {}
    biz_map = (cfg.get("business_rules") or {}).get("businesses") or {}
    pkg_map = (cfg.get("business_rules") or {}).get("packages") or {}
    mos_baselines = ((cfg.get("business_rules") or {}).get("mos") or {}).get("baseline_by_package") or {}

    kqi_cn_map = {
        "resolution": "分辨率",
        "rtt_ms": "时延",
        "jitter_ms": "抖动",
        "buffer_ms": "起播缓冲",
        "bitrate_kbps": "码率/速率",
        "loss_ratio": "丢包率",
        "stall_ratio": "卡顿率",
    }

    biz_rows = []
    for bid, b in biz_map.items():
        res_s = "/".join(f"{r}P" for r in (b.get("resolutions") or [])) or "无"
        lat = b.get("latency_ms_bounds") or []
        lat_s = f"优≤{lat[1]} / 中≤{lat[2]} / 上限{lat[3]}ms" if len(lat) == 4 else "-"
        req_s = "、".join(kqi_cn_map.get(k, k) for k in (b.get("required_kqi") or [])) or "-"
        by_sub = b.get("required_kqi_by_sub_service") or {}
        if by_sub:
            req_s = "；".join(f"{sub}:{'/'.join(kqi_cn_map.get(k, k) for k in ks)}" for sub, ks in by_sub.items())
        opt_s = "、".join(kqi_cn_map.get(k, k) for k in (b.get("optional_kqi") or [])) or "-"
        biz_rows.append(
            f"<tr><td><code>{_esc(bid)}</code></td><td>{_esc(b.get('cn', bid))}</td>"
            f"<td><strong>{_esc(req_s)}</strong></td><td>{_esc(opt_s)}</td>"
            f"<td>{_esc(res_s)}</td><td>{_esc(lat_s)}</td><td>{b.get('bitrate_max_kbps', '-')} kbps</td></tr>"
        )

    pkg_rows = [
        f"<tr><td><code>{_esc(pid)}</code></td><td>{_esc(p.get('cn', pid))}</td>"
        f"<td>MOS ≥ {p.get('mos_baseline') if p.get('mos_baseline') is not None else mos_baselines.get(pid, '-')}</td>"
        f"<td>{'支持' if p.get('allow_low_latency_boost') else '不支持'}</td>"
        f"<td><code>{_esc(json.dumps(p.get('max_resolution_by_business') or {}, ensure_ascii=False))}</code></td></tr>"
        for pid, p in pkg_map.items()
    ]

    plan_rows = []
    for up in user_plans:
        uid = up["persona_id"]
        fc = up.get("sample_factor_card") or {}
        tasks = up.get("planned_tasks") or []
        dim_summary = "、".join(f"{t['primary_tag']}{'(正)' if t['polarity']=='positive' else '(反)'}" for t in tasks)
        plan_rows.append(
            f"<tr><td><button class='jump-link' data-lavish-ui='true' data-jump-user='{_esc(uid)}' data-jump-card='panel-{_esc(uid)}'>{_esc(uid)}</button></td>"
            f"<td>{_esc(up.get('partition'))}</td>"
            f"<td>{_esc(up.get('archetype'))} / {_esc(up.get('package_cn'))}</td>"
            f"<td>{fc.get('time_span_days')}天 / {_esc(fc.get('topology'))} / TTL={fc.get('ttl_days')}天 / 噪音={_esc(fc.get('noise_band'))} / E4={'开' if up.get('e4_enabled') else '关'}</td>"
            f"<td><strong>{len(tasks)} 题</strong></td>"
            f"<td>{_esc(dim_summary)}</td></tr>"
        )

    mod_probs = ratios.get("input_modality_probs") or {}
    return f"""
    <div class="section-card">
      <h2>全局运行配置（resolved_config.json）</h2>
      <div class="logic-grid">
        <div class="logic-card">
          <h3>模型与接口</h3>
          <ul>
            <li>接口：<code>{_esc(llm.get('base_url'))}</code></li>
            <li>文本生成：<code>{_esc(llm.get('generator_model'))}</code>（并发 {llm.get('concurrency')}，温度 {llm.get('temperature')}）</li>
            <li>质量抽检模型：<code>{_esc(llm.get('judge_model'))}</code>（与生成模型分离）</li>
            <li>向量去重：<code>{_esc(llm.get('embedding_model'))}</code>（{llm.get('embedding_dimensions')} 维）</li>
            <li>本地缓存：{'开启' if llm.get('enable_cache') else '关闭'} ｜ 禁静默降级：{'开启' if llm.get('strict_no_fallback') else '关闭'}</li>
          </ul>
        </div>
        <div class="logic-card">
          <h3>规模、切分与动态比例</h3>
          <ul>
            <li>用户数上限：{ds.get('max_users')} ｜ 每人题量：{ds.get('sessions_per_user', {}).get('min')}–{ds.get('sessions_per_user', {}).get('max')} 题</li>
            <li>分区比例：<code>{_esc(json.dumps(ds.get('split_ratios') or {}, ensure_ascii=False))}</code> ｜ E4 用户占比：{float(ds.get('e4_user_ratio', 0))*100:.0f}%</li>
            <li>Stage B 自然语言 / 半结构化：{float(mod_probs.get('natural_language', 0))*100:.0f}% / {float(mod_probs.get('semi_structured_3gpp_opt1', 0))*100:.0f}% ｜ Stage A 半结构化占比：{float(ratios.get('stage_a_semi_structured_ratio', 0))*100:.0f}%</li>
            <li>记忆依赖：{float(ratios.get('requires_memory_ratio', 0))*100:.0f}% ｜ 正向：{float(ratios.get('positive_ratio', 0))*100:.0f}% ｜ 一题多考：{float(ratios.get('composite_ratio', 0))*100:.0f}%</li>
            <li>可选 KQI 比例：{float(ratios.get('optional_user_input_rate', 0))*100:.0f}% ｜ 错别字比例：{float(ratios.get('typo_variant_rate', 0))*100:.0f}% ｜ 单据下限：{float(ratios.get('ticket_ratio_min', 0))*100:.0f}%</li>
          </ul>
        </div>
        <div class="logic-card">
          <h3>质检与去重参数</h3>
          <ul>
            <li>向量查重阈值：余弦 &gt; {qc_cfg.get('cosine_dedup_threshold')}（最多重采样 {qc_cfg.get('max_dedup_resamples')} 次）</li>
            <li>模型抽检比例：{float(qc_cfg.get('llm_audit_sample_rate', 0))*100:.0f}% ｜ 通过最低分：{qc_cfg.get('llm_audit_min_score')} / 5.0</li>
            <li>缺口自动补录轮数：最多 {qc_cfg.get('max_refill_rounds')} 轮 ｜ 随机种子：<code>{cfg.get('seed')}</code></li>
          </ul>
        </div>
      </div>
    </div>

    <div class="section-card">
      <h2>业务大类物理规则目录（对齐 game_solving）</h2>
      <div class="table-wrap">
        <table class="plan-table">
          <thead><tr><th>业务</th><th>中文名</th><th>必选参数</th><th>可选参数</th><th>合法分辨率</th><th>时延区间</th><th>码率上限</th></tr></thead>
          <tbody>{''.join(biz_rows)}</tbody>
        </table>
      </div>
      <details class="fold-box">
        <summary data-lavish-ui="true">展开次要参考：套餐档位与分辨率上限（{len(pkg_rows)} 档）</summary>
        <div class="table-wrap" style="margin-top:8px;">
          <table class="plan-table compact-table">
            <thead><tr><th>档位</th><th>名称</th><th>MOS 基线</th><th>低时延加速</th><th>各业务最高分辨率</th></tr></thead>
            <tbody>{''.join(pkg_rows)}</tbody>
          </table>
        </div>
      </details>
      <details class="fold-box">
        <summary data-lavish-ui="true">展开完整原始配置 JSON（resolved_config.json）</summary>
        <pre class="code-box cfg-box">{_esc(json.dumps(cfg, ensure_ascii=False, indent=2))}</pre>
      </details>
    </div>

    {_render_mos_and_capability_cards(cfg)}

    <div class="section-card">
      <h2>每用户预生成配置单（user_plans.json · 共 {len(user_plans)} 人）</h2>
      <div class="table-wrap">
        <table class="plan-table">
          <thead><tr><th>用户</th><th>分区</th><th>画像 / 套餐</th><th>故事线因子</th><th>分配题量</th><th>主维度配单</th></tr></thead>
          <tbody>{''.join(plan_rows)}</tbody>
        </table>
      </div>
      <details class="fold-box">
        <summary data-lavish-ui="true">展开完整每用户预生成配置 JSON（user_plans.json）</summary>
        <pre class="code-box cfg-box">{_esc(json.dumps(user_plans, ensure_ascii=False, indent=2))}</pre>
      </details>
    </div>
    """


def _render_coverage_tab(
    users: list[dict[str, Any]],
    qc: dict[str, Any],
    summary: dict[str, Any],
    registry: dict[str, Any],
) -> str:
    """Render fine-grained dimension, sub-point, interaction mode, and ratio coverage."""
    all_cases = [c for u in users for c in u["stage_b_eval_cases"]]
    dim_matrix = qc["three_granularity"]["granularity_1_dimensions"]["matrix"]
    g2 = qc["three_granularity"]["granularity_2_sessions"]
    mode_counts = g2["interaction_mode_counts"]

    max_dim_tot = max((d["expanded_total"] for d in dim_matrix), default=1)
    dim_bars = []
    for d in dim_matrix:
        pos_w = round(d["primary_pos"] / max_dim_tot * 100, 1)
        neg_w = round(d["primary_neg"] / max_dim_tot * 100, 1)
        ext_extra = max(0, d["expanded_total"] - d["primary_total"])
        ext_w = round(ext_extra / max_dim_tot * 100, 1)
        dim_bars.append(
            f"<div class='bar-row'><div class='bar-lbl'><strong>{_esc(d['code'])}</strong> {_esc(d['name'])}</div>"
            f"<div class='bar-track'>"
            f"<div class='bar-seg seg-pos' style='width:{pos_w}%'>{d['primary_pos'] or ''}</div>"
            f"<div class='bar-seg seg-neg' style='width:{neg_w}%'>{d['primary_neg'] or ''}</div>"
            f"<div class='bar-seg seg-ext' style='width:{ext_w}%'>{'+' + str(ext_extra) if ext_extra else ''}</div>"
            f"</div><div class='bar-num'>主考 {d['primary_total']}（{d['primary_pos']}正/{d['primary_neg']}反）· 兼考 +{ext_extra}</div></div>"
        )

    def match_b(pred) -> tuple[int, str, str]:
        hits = [c for c in all_cases if pred(c)]
        return (len(hits), hits[0]["persona_id"], hits[0]["case_id"]) if hits else (0, "", "")

    def match_a(pred) -> tuple[int, str, str]:
        hits = [u["persona_id"] for u in users if pred(u)]
        return (len(hits), hits[0], "") if hits else (0, "", "")

    mem_items: list[tuple[str, str, str, int, str, str]] = [
        ("M1 提取", "高频单据提炼长期习惯", "人", *match_a(lambda u: any(p.get("frequency_band") == "high_freq_fastpath" for p in u["final_gold_memory_state"]["semantic_memory"]["preferences"].values()))),
        ("M1 提取", "对话立规矩 + 小区场所绑定", "人", *match_a(lambda u: bool(u["final_gold_memory_state"].get("cell_venue_bindings")))),
        ("M1 提取", "纯咨询不误写入记忆", "题", *match_b(lambda c: c["primitive"] == "m1_noise_and_passive_reject")),
        ("M1 提取", "短单噪音不入偏好", "人", *match_a(lambda u: any(e["role"] == "short_ticket_noise" for e in u["stage_a_events"]))),
        ("M1 提取", "卡顿异常单不入偏好", "人", *match_a(lambda u: any(e.get("run_status") == "stalling" for e in u["stage_a_events"]))),
        ("M2 演进", "临时支线 TTL 生效与到期回退", "人", *match_a(lambda u: any(s.get("status") == "expired" for s in u["final_gold_memory_state"]["semantic_memory"]["superseded"]))),
        ("M2 演进", "隐式高频自然迁移替代旧习惯", "人", *match_a(lambda u: any(s.get("superseded_reason") == "data_driven_implicit_migration" for s in u["final_gold_memory_state"]["semantic_memory"]["superseded"]))),
        ("M2 演进", "临时变更与场所确认（I2.5）", "题", *match_b(lambda c: c["primitive"] == "m2_ttl_and_explicit_update")),
        ("M2 演进", "弱频次（1-2次）不误升强习惯", "题", *match_b(lambda c: c["primitive"] == "m2_stale_or_cross_scope_leak")),
        ("M2 演进", "双源参数冲突裁决", "人", *match_a(lambda u: bool(u["final_gold_memory_state"]["semantic_memory"].get("conflict_log")))),
        ("M3 检索", "用记忆题定向召回（过程观测）", "题", *match_b(lambda c: bool(c.get("requires_memory")) and bool(c.get("gold_evidence_node_ids")))),
        ("M3 检索", "免记忆题防误引（FRR/NIR 观测）", "题", *match_b(lambda c: not bool(c.get("requires_memory")))),
        ("F1 情景", "运行质量指代（顺畅 / 排除卡顿）", "题", *match_b(lambda c: c.get("subtype_id") == "F1_POS_QUALITY_FILTER" or (not c.get("subtype_id") and c["primitive"] == "f1_episodic_time_quality_ref"))),
        ("F1 情景", "相对时间指代与平移重算", "题", *match_b(lambda c: c.get("subtype_id") == "F1_POS_TIME_SHIFT" or (not c.get("subtype_id") and c["primitive"] == "f1_episodic_time_quality_ref"))),
        ("F1 情景", "同应用业务与子应用指代", "题", *match_b(lambda c: c.get("subtype_id") == "F1_POS_SUB_APP" or (not c.get("subtype_id") and c["primitive"] in ("f1_episodic_time_quality_ref", "f1_ambiguous_or_unexecuted_ref")))),
        ("F1 情景", "历史场所跨通道指代", "题", *match_b(lambda c: c.get("subtype_id") == "F1_POS_VENUE_REF" or (not c.get("subtype_id") and c["primary_tag"] == "F1" and c["requires_memory"] and any(w in str(c.get("user_turn1") or "") for w in ("会议室", "工位", "酒店", "客厅", "书房", "咖啡"))))),
        ("F1 情景", "同日多场指代歧义澄清", "题", *match_b(lambda c: c.get("subtype_id") == "F1_NEG_SAME_DAY_AMBIGUOUS" or (not c.get("subtype_id") and c["primitive"] == "f1_ambiguous_or_unexecuted_ref"))),
        ("F2 语义", "个性化表达还原（腾会/小破站等）", "题", *match_b(lambda c: c.get("subtype_id") == "F2_POS_ALIAS_SCOPED" or (not c.get("subtype_id") and c["primitive"] in ("f2_alias_and_scoped_pref", "f2_periodic_schedule_restore", "m3_targeted_memory_retrieval")))),
        ("F2 语义", "按场景隔离应用偏好", "题", *match_b(lambda c: c.get("subtype_id") in ("F2_POS_MULTI_SCENE_ISOLATION", "M2_NEG_UNMODIFIED_PRESERVE") or (not c.get("subtype_id") and c["primitive"] in ("f2_alias_and_scoped_pref", "m2_stale_or_cross_scope_leak")))),
        ("F2 语义", "周期规律归纳与缺省时间补全", "题", *match_b(lambda c: c["primitive"] == "f2_periodic_schedule_restore")),
        ("F2 语义", "冷启动（0 历史）不盲猜", "题", *match_b(lambda c: c.get("subtype_id") == "F2_NEG_COLD_START" or (not c.get("subtype_id") and c["primitive"] == "f2_cold_start_no_guess"))),
        ("F3 程序", "6 类业务程序经验正向泛化执行", "题", *match_b(lambda c: c["primitive"] == "f3_procedural_clarify_and_route")),
        ("F3 程序", "6 类程序经验留出泛化（E4 正例）", "题", *match_b(lambda c: c["primitive"] == "e4_stage_gain_generalize")),
        ("F3 程序", "程序经验禁用边界不误套（反例）", "题", *match_b(lambda c: c["primitive"] in ("f3_forbidden_boundary_no_overapply", "e4_stage_gain_counterexample"))),
        ("F3 程序", "6 类程序经验池多用户沉淀覆盖", "人", *match_a(lambda u: any(p.get("status", "active") == "active" for p in (u["final_gold_memory_state"].get("procedural_memory") or [])))),
    ]

    int_items: list[tuple[str, str, str, int, str, str]] = [
        ("要素与结构", "单业务精确直达解析（I1.1）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I1.1")),
        ("要素与结构", "前后台并发双意图拆分", "题", *match_b(lambda c: isinstance(c.get("gold_intent_template"), dict) and isinstance(c["gold_intent_template"].get("multi_intents"), list) and c["gold_intent_template"].get("multi_intent_relation", "concurrent_parallel") == "concurrent_parallel")),
        ("要素与结构", "跨时段/跨场所独立多意图拆分", "题", *match_b(lambda c: isinstance(c.get("gold_intent_template"), dict) and c["gold_intent_template"].get("multi_intent_relation") == "independent_non_concurrent")),
        ("要素与结构", "否定保护（开 A 不动 B）", "题", *match_b(lambda c: c["primitive"] == "i1_negation_protect_and_tradeoff")),
        ("要素与结构", "跨天 +1 日期顺延", "题", *match_b(lambda c: "cross_day_plus1" in (c.get("expression_tags") or []))),
        ("要素与结构", "含可选 KQI 参数", "题", *match_b(lambda c: "with_optional_kqi" in (c.get("expression_tags") or []))),
        ("要素与结构", "时间表达 · 中文口语钟点起止", "题", *match_b(lambda c: "time_style:colloquial_cn_clock" in (c.get("expression_tags") or []))),
        ("要素与结构", "时间表达 · 24小时数字起止", "题", *match_b(lambda c: "time_style:digital_24h_range" in (c.get("expression_tags") or []))),
        ("要素与结构", "时间表达 · 开始时刻+持续时长", "题", *match_b(lambda c: "time_style:start_plus_duration" in (c.get("expression_tags") or []))),
        ("要素与结构", "时间表达 · 相对此刻偏移+时长", "题", *match_b(lambda c: "time_style:relative_lead_plus_duration" in (c.get("expression_tags") or []))),
        ("话术与表达", "话术句式 · 直接明确指令式", "题", *match_b(lambda c: "speech_act:direct_command" in (c.get("expression_tags") or []))),
        ("话术与表达", "话术句式 · 礼貌询问协商式", "题", *match_b(lambda c: "speech_act:polite_consult" in (c.get("expression_tags") or []))),
        ("话术与表达", "话术句式 · 场景痛点铺垫式", "题", *match_b(lambda c: "speech_act:context_complaint_lead" in (c.get("expression_tags") or []))),
        ("话术与表达", "话术句式 · 简短快节奏口令式", "题", *match_b(lambda c: "speech_act:concise_shorthand" in (c.get("expression_tags") or []))),
        ("话术与表达", "习惯代称 · 口语短语轮换覆盖", "题", *match_b(lambda c: "habit_phrasing" in (c.get("expression_tags") or []))),
        ("话术与表达", "KQI 表达 · 标准参数规格", "题", *match_b(lambda c: "kqi_style:numeric_standard" in (c.get("expression_tags") or []))),
        ("话术与表达", "KQI 表达 · 口语简写单位", "题", *match_b(lambda c: "kqi_style:colloquial_units" in (c.get("expression_tags") or []))),
        ("话术与表达", "KQI 表达 · 体验效果带出指标", "题", *match_b(lambda c: "kqi_style:experience_first" in (c.get("expression_tags") or []))),
        ("话术与表达", "应用指代 · 个性化口语别名", "题", *match_b(lambda c: "app_ref:personalized_alias" in (c.get("expression_tags") or []))),
        ("话术与表达", "应用指代 · 规范全称表达", "题", *match_b(lambda c: "app_ref:standard_name" in (c.get("expression_tags") or []))),
        ("要素与结构", "半结构化输入（8 键结构）", "题", *match_b(lambda c: c["input_modality"] == "semi_structured_3gpp_opt1")),
        ("语用与模糊", "间接抱怨 / 隐式诉求（I2.9）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I2.9")),
        ("语用与模糊", "仅咨询不执行拦截（I1.5）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I1.5")),
        ("语用与模糊", "上下文复用（“老样子”）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I1.3")),
        ("语用与模糊", "缺参澄清 / 歧义消解（I2.1 / I2.2）", "题", *match_b(lambda c: c["expected_interaction_mode"] in ("I2.1", "I2.2"))),
        ("语用与模糊", "可控错别字鲁棒", "题", *match_b(lambda c: "typo_variant" in (c.get("expression_tags") or []))),
        ("违规与多轮", "超套餐 / 超上限协商降档（I2.6）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I2.6" and c["primitive"] == "i3_mos_negotiate_and_multiturn_revise")),
        ("违规与多轮", "澄清中反问套餐规则（I3.4）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I3.4")),
        ("违规与多轮", "中途改口重置旧约束（I3.5）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I3.5")),
        ("违规与多轮", "域外拒识（查话费 / 退订）", "题", *match_b(lambda c: c["primitive"] == "i3_ood_chitchat_and_midturn_switch" and ("话费" in str(c.get("user_turn1")) or "账单" in str(c.get("user_turn1"))))),
        ("违规与多轮", "日常闲聊快速收口", "题", *match_b(lambda c: c["primitive"] == "i3_ood_chitchat_and_midturn_switch" and "话费" not in str(c.get("user_turn1")) and "账单" not in str(c.get("user_turn1")))),
    ]

    def _chips(items: list[tuple[str, str, str, int, str, str]]) -> tuple[str, int, int]:
        out, hit = [], 0
        for grp, name, unit, cnt, uid, cid in items:
            if cnt > 0:
                hit += 1
            cls = "m-chip hit" if cnt > 0 else "m-chip miss"
            if cnt > 0 and cid:
                ex = f"<button class='jump-link sm-jump' data-lavish-ui='true' data-jump-user='{uid}' data-jump-card='card-{_esc(cid)}'>例: {_esc(cid)}</button>"
            elif cnt > 0 and uid:
                ex = f"<button class='jump-link sm-jump' data-lavish-ui='true' data-jump-user='{uid}' data-jump-card='panel-{uid}'>例: {uid} Stage A</button>"
            else:
                ex = "<span class='miss-tag'>未覆盖</span>"
            out.append(
                f"<div class='{cls}'><div class='m-top'><span class='sub-grp'>{_esc(grp)}</span>"
                f"<span class='m-cnt'>{cnt} {unit}</span></div><div class='m-name'>{_esc(name)}</div><div class='m-ex'>{ex}</div></div>"
            )
        return "".join(out), hit, len(items)

    mem_html, mem_hit, mem_tot = _chips(mem_items)
    int_html, int_hit, int_tot = _chips(int_items)

    reg_modes = registry.get("interaction_modes") or []
    cov_m = sum(1 for m in reg_modes if mode_counts.get(m["code"], 0) > 0)
    mode_chips = "".join(
        f"<div class='m-chip {'hit' if mode_counts.get(m['code'], 0) > 0 else 'miss'}'>"
        f"<div class='m-top'><code>{_esc(m['code'])}</code><span class='m-cnt'>{int(mode_counts.get(m['code'], 0))} 题</span></div>"
        f"<div class='m-name'>{_esc(m['name'])}</div></div>"
        for m in reg_modes
    )

    act, tgt = g2["actual_ratios"], g2["target_ratios"]
    gauges = "".join(
        f"<div class='gauge-item'><div class='gauge-top'><span>{_esc(lbl)}</span>"
        f"<span><strong>{av*100:.1f}%</strong>（目标 {tv*100:.0f}% · {_esc(cnt_s)}）</span></div>"
        f"<div class='gauge-bar'><div class='gauge-fill' style='width:{min(100, av*100):.1f}%'></div>"
        f"<div class='gauge-target' style='left:{min(100, tv*100):.1f}%'></div></div></div>"
        for lbl, av, tv, cnt_s in [
            ("自然语言输入", act["natural_language_ratio"], tgt["natural_language_ratio"], f"{g2['input_modality_counts'].get('natural_language', 0)} 题"),
            ("半结构化输入", act["semi_structured_3gpp_opt1_ratio"], tgt["semi_structured_3gpp_opt1_ratio"], f"{g2['input_modality_counts'].get('semi_structured_3gpp_opt1', 0)} 题"),
            ("需要记忆的题", act["requires_memory_ratio"], tgt["requires_memory_ratio"], f"{sum(1 for c in all_cases if c['requires_memory'])} 题"),
            ("正向样例占比", act["positive_ratio"], tgt["positive_ratio"], f"{sum(1 for c in all_cases if c['polarity']=='positive')} 题"),
            ("一题多考占比", act["composite_ratio"], tgt["composite_ratio"], f"{sum(1 for c in all_cases if c['is_composite'])} 题"),
        ]
    )

    sim_cnt = Counter((c.get("user_simulator_spec") or {}).get("simulator_persona", "单轮无需模拟器") for c in all_cases)
    freq_cnt = g2["frequency_band_counts"]
    act_cnt = Counter(classify_reference_action(c)[1] for c in all_cases)
    split_cnt = Counter(c["partition"] for c in all_cases)

    def _dist(title: str, pairs: list[tuple[str, int]], cls: str) -> str:
        mx = max((v for _, v in pairs), default=1)
        rows = "".join(
            f"<div class='mini-row'><span class='mini-k'>{_esc(k)}</span>"
            f"<div class='mini-track'><div class='mini-fill {cls}' style='width:{round(v/mx*100,1) if mx else 0}%'></div></div>"
            f"<span class='mini-v'>{v}</span></div>"
            for k, v in pairs
        )
        return f"<div class='dist-card'><h3>{_esc(title)}</h3>{rows}</div>"

    return f"""
    <div class="kpi-row">
      <div class="kpi"><div class="k-lbl">样本规模</div><div class="k-val">{summary['total_users']} 人 / {summary['total_sessions']} 题</div></div>
      <div class="kpi"><div class="k-lbl">维度覆盖</div><div class="k-val" style="color:var(--ok-fg)">{len(dim_matrix)} / {len(dim_matrix)}</div></div>
      <div class="kpi"><div class="k-lbl">记忆 / 意图细项</div><div class="k-val">{mem_hit}/{mem_tot} · {int_hit}/{int_tot}</div></div>
      <div class="kpi"><div class="k-lbl">交互模式覆盖</div><div class="k-val">{cov_m} / {len(reg_modes)}</div></div>
      <div class="kpi"><div class="k-lbl">规则与不变量校验</div><div class="k-val" style="color:var(--ok-fg)">{summary['deterministic_errors']} 错误</div></div>
    </div>
    <div class="section-card">
      <h2>大维度覆盖（{len(dim_matrix)} / {len(dim_matrix)}）</h2>
      <div class="legend-row">
        <span><i class="lg-dot seg-pos"></i> 主考正向</span>
        <span><i class="lg-dot seg-neg"></i> 主考反例</span>
        <span><i class="lg-dot seg-ext"></i> 一题兼考</span>
      </div>
      <div class="bars-wrap">{''.join(dim_bars)}</div>
    </div>
    <div class="section-card"><h2>记忆评测细项覆盖（{mem_hit} / {mem_tot}）</h2><div class="mode-grid sub-grid">{mem_html}</div></div>
    <div class="section-card"><h2>意图与表达细项覆盖（{int_hit} / {int_tot}）</h2><div class="mode-grid sub-grid">{int_html}</div></div>
    <div class="section-card"><h2>21 种交互模式覆盖（{cov_m} / {len(reg_modes)}）</h2><div class="mode-grid">{mode_chips}</div></div>
    <div class="section-card"><h2>比例核对（实测 / 目标）</h2><div class="gauge-grid">{gauges}</div></div>
    <div class="dist-grid">
      {_dist("参考 Agent 动作", sorted(act_cnt.items(), key=lambda x: -x[1]), "seg-blue")}
      {_dist("用户模拟器（6 类）", [(k, sim_cnt.get(raw, 0)) for raw, k in [("单轮无需模拟器", "单轮无需模拟器"), ("Precise", "Precise（精确配合）"), ("Partial-Vague", "Partial-Vague（挤牙膏）"), ("Off-Focus", "Off-Focus（跑题吐槽）"), ("Refusal", "Refusal（甩手拒答）"), ("Contradictory", "Contradictory（中途改口）"), ("Factually-Wrong", "Factually-Wrong（错误前提）")]], "seg-pos")}
      {_dist("记忆频次梯度", [("高频（≥4 次）", freq_cnt.get("high_freq_fastpath", 0)), ("冷启动（0 次）", freq_cnt.get("cold_start", 0)), ("弱频次（1–2 次）", freq_cnt.get("weak_confirm", 0))], "seg-ext")}
      {_dist("数据分区题量", [(sp, split_cnt.get(sp, 0)) for sp in ("Dev", "Eval", "Held-out")], "seg-neg")}
    </div>
    """


def _render_overview_tab(cfg: dict[str, Any]) -> str:
    llm = cfg.get("llm") or {}
    return f"""
    <div class="section-card">
      <h2>构造流程</h2>
      <div class="flow-strip">
        <div class="flow-step"><div class="st-num">1</div><div class="st-title">读评测维度表</div><div class="st-desc">从 Excel 同步 10 个维度、21 种交互模式和 6 类模拟器配置。</div></div>
        <div class="flow-step"><div class="st-num">2</div><div class="st-title">抽真实用户画像</div><div class="st-desc">从 300 条核心网画像分层抽样，按人切分 Dev / Eval / Held-out，补全场所与口吻。</div></div>
        <div class="flow-step"><div class="st-num">3</div><div class="st-title">反向配题</div><div class="st-desc">按维度权重与正反比例给每人分题，同人题型不重复，保证各维度覆盖。</div></div>
        <div class="flow-step"><div class="st-num">4</div><div class="st-title">先定剧本与答案</div><div class="st-desc">生成 Stage A 历史流、6 个记忆快照、Stage B 标准答案与能力编排图（capability_plan）。</div></div>
        <div class="flow-step"><div class="st-num">5</div><div class="st-title">调百炼写文本</div><div class="st-desc">Flash 模型把剧本写成口语或半结构化输入，向量模型查重（&gt;0.88 重生成）。</div></div>
        <div class="flow-step"><div class="st-num">6</div><div class="st-title">自动校验与补题</div><div class="st-desc">跑规则、MOS、能力图 DAG 和记忆不变量，淘汰不合格题并补缺口，再换独立模型抽检。</div></div>
        <div class="flow-step"><div class="st-num">7</div><div class="st-title">拆分导出与复核</div><div class="st-desc">拆成被测输入与标准答案，重载校验零泄露，生成本懒渲染工作台供高效复核。</div></div>
      </div>
    </div>
    <div class="section-card">
      <h2>人工质检辅助机制（异常优先 + 三联核对）</h2>
      <div class="logic-grid">
        <div class="logic-card">
          <h3>红 / 黄 / 绿异常优先队列</h3>
          <ul>
            <li><strong>红（硬错）</strong>：MOS 低于套餐基线、时间差错误、能力图校验异常、引用证据缺失或语义初筛告警，默认排在最前。</li>
            <li><strong>黄（边界待确认）</strong>：MOS 擦边达标、跨天 +1、错别字、E4 双阶段留出、并发/跨时段双意图、复杂多轮改口。</li>
            <li><strong>快捷键提效</strong>：<code>J/K</code> 切题、<code>1</code> 通过、<code>2</code> 标问题、<code>E</code> 展开三联证据链，支持按 6 类归因导出清单。</li>
          </ul>
        </div>
        <div class="logic-card">
          <h3>单据↔对话配合与记忆三联核对</h3>
          <ul>
            <li><strong>单据↔对话配合表</strong>：逐条说明每个单据/对话的作用定位、与前后对话/单据的时间差和触发/印证关系。</li>
            <li><strong>记忆蓝图→载体→快照三联表</strong>：对照展示每条绑定、简称、偏好与经验的有效区间、落盘载体构成及 6 检查点轨迹。</li>
            <li><strong>真值实时核算条</strong>：每道 Stage B 题顶部直接展示实算 <code>Q/I/V/MOS</code> 余量、时间窗核算与 <code>capability_plan</code> 摘要。</li>
          </ul>
        </div>
        <div class="logic-card">
          <h3>调用接口与模型（阿里云百炼 DashScope）</h3>
          <ul>
            <li>文本生成：<code>{_esc(llm.get('generator_model'))}</code>（Stage A/B 自然语言与半结构化渲染）</li>
            <li>向量查重：<code>{_esc(llm.get('embedding_model'))}</code>（{llm.get('embedding_dimensions')} 维，余弦 &gt;{cfg.get('qc', {}).get('cosine_dedup_threshold')} 重采样）</li>
            <li>质量抽检：<code>{_esc(llm.get('judge_model'))}</code>（独立模型盲审表达自然度与 Stage A 记忆可读性）</li>
          </ul>
        </div>
      </div>
    </div>
    """


def _render_triage_tab(triage_cases: list[dict[str, Any]]) -> str:
    red_cnt = sum(1 for c in triage_cases if c["audit"]["severity"] == "red")
    yel_cnt = sum(1 for c in triage_cases if c["audit"]["severity"] == "yellow")
    grn_cnt = len(triage_cases) - red_cnt - yel_cnt
    return f"""
    <div class="kpi-row">
      <div class="kpi"><div class="k-lbl">总评测题量</div><div class="k-val">{len(triage_cases)} 题</div></div>
      <div class="kpi"><div class="k-lbl">红 · 硬错（优先看）</div><div class="k-val" style="color:var(--err-fg)">{red_cnt} 题</div></div>
      <div class="kpi"><div class="k-lbl">黄 · 边界待确认</div><div class="k-val" style="color:var(--warn-fg)">{yel_cnt} 题</div></div>
      <div class="kpi"><div class="k-lbl">绿 · 常规抽检</div><div class="k-val" style="color:var(--ok-fg)">{grn_cnt} 题</div></div>
      <div class="kpi"><div class="k-lbl">人工已复核</div><div class="k-val" id="kpi-reviewed">0 / {len(triage_cases)}</div></div>
      <div class="kpi"><div class="k-lbl">标为问题</div><div class="k-val" style="color:var(--err-fg)" id="kpi-issues">0 题</div></div>
    </div>
    <div class="section-card">
      <div class="stage-b-bar">
        <h2>异常优先质检队列（红 → 黄 → 绿自动排序）</h2>
        <div class="filter-bar">
          <button class="flt-btn triage-flt active" data-lavish-ui="true" data-filter="all">全部 ({len(triage_cases)})</button>
          <button class="flt-btn triage-flt" data-lavish-ui="true" data-filter="red">红·硬错 ({red_cnt})</button>
          <button class="flt-btn triage-flt" data-lavish-ui="true" data-filter="red_yellow">红+黄 ({red_cnt + yel_cnt})</button>
          <button class="flt-btn triage-flt" data-lavish-ui="true" data-filter="unreviewed">未复核</button>
          <button class="flt-btn triage-flt" data-lavish-ui="true" data-filter="issue">已标问题</button>
          <button class="flt-btn triage-flt" data-lavish-ui="true" data-filter="opt1">半结构化</button>
          <button class="flt-btn triage-flt" data-lavish-ui="true" data-filter="multi">多意图</button>
          <button class="flt-btn triage-flt" data-lavish-ui="true" data-filter="e4">E4对照</button>
          <input type="text" class="search-inp" id="triageSearch" placeholder="搜索题号/用户/关键词..." data-lavish-ui="true">
        </div>
      </div>
      <div class="pager">
        <button class="btn" id="triagePrev" data-lavish-ui="true">上一页</button>
        <span id="triage-page-info">加载中...</span>
        <button class="btn" id="triageNext" data-lavish-ui="true">下一页</button>
      </div>
      <div id="triage-list"></div>
    </div>
    """


def _render_e4_card(u: dict[str, Any], snap_by_label: dict[str, dict[str, Any]]) -> str:
    if not u.get("e4_enabled"):
        return ""
    s1 = snap_by_label.get("Stage1_Freeze") or {}
    s2 = snap_by_label.get("StageA_End") or {}
    ms1 = s1.get("gold_memory_state") or {}
    ms2 = s2.get("gold_memory_state") or {}
    p1_cnt = len((ms1.get("semantic_memory") or {}).get("preferences") or {})
    p2_cnt = len((ms2.get("semantic_memory") or {}).get("preferences") or {})
    proc1 = [p for p in (ms1.get("procedural_memory") or []) if p.get("status", "active") == "active"]
    proc2 = [p for p in (ms2.get("procedural_memory") or []) if p.get("status", "active") == "active"]
    proc2_inv = [p for p in (ms2.get("procedural_memory") or []) if p.get("status") == "invalidated"]
    proc2_items = "".join(
        f"<li><code>{_esc(p['strategy_id'])}</code>：{_esc(p['action'])}（禁用边界：{_esc(p['forbidden_boundary'])}）</li>"
        for p in proc2
    ) + "".join(
        f"<li><code>{_esc(p['strategy_id'])}</code> [已作废]：{_esc(p.get('invalidated_reason') or '已推翻不重放')}</li>"
        for p in proc2_inv
    ) or "<li>无</li>"

    rows = []
    for c in u["stage_b_eval_cases"]:
        if not (c.get("is_e4_heldout") or c.get("primary_tag") == "E4"):
            continue
        cid = c["case_id"]
        is_pos = c.get("polarity") == "positive"
        u1 = str(c.get("user_turn1") or "")
        if len(u1) > 78:
            u1 = u1[:78] + "…"
        gt_brief = _format_gt_brief(c.get("gold_intent_template") or {}, "with_optional_kqi" in (c.get("expression_tags") or []))
        before_exp = "无弱覆盖降档经验：易泛泛追问或误套高规格，收敛慢" if is_pos else "无降档经验干扰，按常规参数直接执行"
        after_exp = f"命中历史避错经验，主动建议降一档并收敛至：{gt_brief}" if is_pos else f"识别常规稳定信号禁用边界，保持 {gt_brief} 直接执行"
        rows.append(
            f"<tr><td><button class='jump-inline' data-lavish-ui='true' data-jump-card='card-{_esc(cid)}'>{_esc(cid)}</button></td>"
            f"<td>{'正例（测 ΔEM 与提速）' if is_pos else '反例（测常规稳定信号防负迁移）'}<br/><code>{_esc(c['expected_interaction_mode'])}</code></td>"
            f"<td>{_esc(u1)}</td><td>{_esc(before_exp)}</td><td>{_esc(after_exp)}</td></tr>"
        )
    return f"""
      <div class="section-card">
        <h2>E4 双阶段留出对照（Stage1_Freeze 对比 StageA_End）</h2>
        <div class="e4-compare">
          <div class="e4-col">
            <h3>阶段 1 冻结基线：Stage1_Freeze（<code>{_esc(s1.get('node_id', '-'))}</code> · {_esc(s1.get('timestamp', '-'))}）</h3>
            <ul><li>活跃偏好 <strong>{p1_cnt}</strong> 条，程序经验 <strong>{len(proc1)}</strong> 条（积累前基线）</li></ul>
          </div>
          <div class="e4-col after">
            <h3>阶段 2 全量快照：StageA_End（<code>{_esc(s2.get('node_id', '-'))}</code> · {_esc(s2.get('timestamp', '-'))}）</h3>
            <ul><li>活跃偏好 <strong>{p2_cnt}</strong> 条，已沉淀程序经验 <strong>{len(proc2)}</strong> 条</li>{proc2_items}</ul>
          </div>
        </div>
        <div class="table-wrap"><table class="plan-table"><thead><tr><th>留出题号</th><th>考察目的</th><th>首轮输入摘要</th><th>挂载 Stage1_Freeze</th><th>挂载 StageA_End</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
      </div>
    """


def _build_user_data(
    u: dict[str, Any],
    dim_name_map: dict[str, str],
    mode_name_map: dict[str, str],
    rule_engine: BusinessRuleEngine,
    capability_registry: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]], int, int]:
    """Assemble compact JSON data payload for one user and its Stage B triage cards."""
    uid = u["persona_id"]
    prof = u["profile"]
    fc = u.get("sample_factor_card") or {}
    snap_by_label = {s["checkpoint_label"]: s for s in (u.get("multi_point_snapshots") or [])}
    ck_by_node: dict[str, list[str]] = {}
    for s in u.get("multi_point_snapshots") or []:
        ck_by_node.setdefault(s["node_id"], []).append(s["checkpoint_label"])
    s1_info = snap_by_label.get("Stage1_Freeze") or {}
    s2_info = snap_by_label.get("StageA_End") or {}
    s1_proc = len([p for p in ((s1_info.get("gold_memory_state") or {}).get("procedural_memory") or []) if p.get("status", "active") == "active"])
    s2_proc = len([p for p in ((s2_info.get("gold_memory_state") or {}).get("procedural_memory") or []) if p.get("status", "active") == "active"])

    stage_a_dlgs: list[dict[str, Any]] = []
    semi_a_cnt = nl_a_cnt = 0
    for ev in u["stage_a_events"]:
        if ev["carrier"] != "dialogue":
            continue
        is_sa_opt1 = ev.get("input_modality") == "semi_structured_3gpp_opt1"
        semi_a_cnt += 1 if is_sa_opt1 else 0
        nl_a_cnt += 0 if is_sa_opt1 else 1
        turns_out = []
        for t_i, t in enumerate(ev.get("dialogue_turns") or []):
            who = "用户" if t["role"] == "user" else "助手"
            is_pre = bool(is_sa_opt1 and t_i == 0 and t["role"] == "user")
            content = str(t["content"])
            if is_pre:
                try:
                    content = json.dumps(json.loads(content), ensure_ascii=False, indent=2)
                except Exception:
                    pass
            turns_out.append({"who": who, "content": content, "is_pre": is_pre})
        stage_a_dlgs.append({
            "node_id": ev["node_id"],
            "checkpoints": ck_by_node.get(ev["node_id"], []),
            "is_opt1": is_sa_opt1,
            "role": ev["role"],
            "timestamp": ev["timestamp"],
            "app": ev.get("app"),
            "venue": ev.get("venue"),
            "turns": turns_out,
        })

    snaps_out = []
    for s in u.get("multi_point_snapshots") or []:
        ms = s["gold_memory_state"]
        sem = ms.get("semantic_memory") or {}
        proc_all = ms.get("procedural_memory") or []
        snaps_out.append({
            "label": s["checkpoint_label"],
            "node_id": s.get("node_id"),
            "timestamp": s.get("timestamp"),
            "prefs_cnt": len(sem.get("preferences") or {}),
            "sup_cnt": len(sem.get("superseded") or []),
            "proc_cnt": len([p for p in proc_all if p.get("status", "active") == "active"]),
            "inv_cnt": len([p for p in proc_all if p.get("status") == "invalidated"]),
            "conf_cnt": len(sem.get("conflict_log") or []),
            "compact_json": json.dumps(_compact_memory_state(ms), ensure_ascii=False, indent=2),
        })

    coop_rows = audit_stage_a_carrier_cooperation(u, rule_engine)
    lineage_rows = audit_memory_blueprint_lineage(u)

    cases_out: list[dict[str, Any]] = []
    red_cnt = yel_cnt = 0
    for c in u["stage_b_eval_cases"]:
        cat, badge, action_desc = classify_reference_action(c)
        flags = detect_qa_flags(c, u)
        audit = audit_stage_b_case(c, u, rule_engine, capability_registry, flags)
        if audit["severity"] == "red":
            red_cnt += 1
        elif audit["severity"] == "yellow":
            yel_cnt += 1
        etags = c.get("expression_tags") or []
        is_opt1 = c["input_modality"] == "semi_structured_3gpp_opt1"
        is_e4 = bool(c.get("is_e4_heldout") or c.get("primary_tag") == "E4")
        gt = c.get("gold_intent_template")
        multi_rel = ""
        if isinstance(gt, dict) and isinstance(gt.get("multi_intents"), list):
            multi_rel = gt.get("multi_intent_relation") or "concurrent_parallel"
        p_code, m_code = c["primary_tag"], c["expected_interaction_mode"]
        sim_raw = (c.get("user_simulator_spec") or {}).get("simulator_persona")
        e4_banner = (
            f"<strong>E4 双阶段留出题：</strong>分别加载 <code>Stage1_Freeze</code>（{_esc(s1_info.get('node_id', '-'))}，程序经验 {s1_proc} 条）与 "
            f"<code>StageA_End</code>（{_esc(s2_info.get('node_id', '-'))}，程序经验 {s2_proc} 条）各跑一次；"
            f"{'正例测 ΔEM 与收敛提速。' if c['polarity'] == 'positive' else '反例测常规稳定信号不误降档。'}"
            if is_e4
            else ""
        )
        cases_out.append({
            "case_id": c["case_id"],
            "uid": uid,
            "cat": cat,
            "badge": badge,
            "action_desc": action_desc,
            "mode": m_code,
            "mode_cn": mode_name_map.get(m_code, ""),
            "p_code": p_code,
            "p_cn": dim_name_map.get(p_code, p_code),
            "pol_cn": "正向" if c["polarity"] == "positive" else "反例",
            "sec_tags": " / ".join(f"{sc} {dim_name_map.get(sc, '')}".strip() for sc in (c.get("secondary_tags") or [])) or "-",
            "sim_disp": f"{sim_raw}（{SIM_CN_MAP.get(sim_raw, '')}）" if sim_raw else "无（单轮）",
            "checkpoint_anchor": c.get("checkpoint_anchor", ""),
            "frequency_band": c.get("frequency_band", ""),
            "query_timestamp": c.get("query_timestamp", ""),
            "is_opt1": is_opt1,
            "opt1_obj": c.get("user_turn1_structured_opt1") if is_opt1 else None,
            "user_turn1": str(c.get("user_turn1") or ""),
            "ref_dlg": build_reference_dialogue(c),
            "gt_json": json.dumps(gt, ensure_ascii=False, indent=2) if gt is not None else "null",
            "sim_json": json.dumps(c.get("user_simulator_spec"), ensure_ascii=False, indent=2) if c.get("user_simulator_spec") else "null",
            "is_cross": "cross_day_plus1" in etags,
            "has_opt_kqi": "with_optional_kqi" in etags,
            "has_typo": "typo_variant" in etags,
            "is_e4": is_e4,
            "multi_rel": multi_rel,
            "e4_banner": e4_banner,
            "audit": audit,
        })

    total_a = len(u["stage_a_events"])
    user_payload = {
        "partition": u["partition"],
        "source_seed_id": prof["source_seed_id"],
        "archetype": prof["archetype"],
        "package_cn": prof["package_cn"],
        "mos_baseline": prof["mos_baseline"],
        "loc_map_json": json.dumps(prof["location_mapping_hidden"], ensure_ascii=False),
        "aliases_json": json.dumps(prof["private_aliases"], ensure_ascii=False),
        "factor_summary": f"{fc.get('time_span_days')}天 / {fc.get('density')} / {fc.get('topology')} / TTL={fc.get('ttl_days')}天 / 噪音={fc.get('noise_band')} / E4={'开' if fc.get('e4_enabled') else '关'}",
        "e4_enabled": bool(u.get("e4_enabled")),
        "stage_a_total": total_a,
        "stage_a_header": f"历史交互（共 {len(stage_a_dlgs)} 段：自然语言 {nl_a_cnt} 段 + 半结构化 {semi_a_cnt} 段，占 Stage A {len(stage_a_dlgs)/max(1, total_a)*100:.0f}%）",
        "stage_a_dlgs": stage_a_dlgs,
        "snapshots": snaps_out,
        "coop_rows": coop_rows,
        "lineage_rows": lineage_rows,
        "e4_card_html": _render_e4_card(u, snap_by_label),
        "cases": cases_out,
    }
    return user_payload, cases_out, red_cnt, yel_cnt


def build_and_write_qa_workbench(
    dashboard_root: Path,
    run_id: str,
    samples: list[dict[str, Any]],
    cfg: dict[str, Any],
    registry: dict[str, Any],
    qc_report: dict[str, Any],
    run_summary: dict[str, Any],
    user_plans: list[dict[str, Any]],
) -> Path:
    """Build and atomically write the lazy-rendered interactive HTML QA & config/coverage workbench."""
    users = sorted(samples, key=lambda u: u["persona_id"])
    dim_name_map = {d["code"]: d["name"] for d in registry.get("minimal_dimensions") or []}
    mode_name_map = {m["code"]: m["name"] for m in registry.get("interaction_modes") or []}
    rule_engine = BusinessRuleEngine(cfg["business_rules"])
    cap_reg = cfg.get("capability_registry") or load_config().get("capability_registry")

    users_payload: dict[str, Any] = {}
    triage_cases: list[dict[str, Any]] = []
    tab_btns: list[str] = []
    empty_panels: list[str] = []

    for u in users:
        uid = u["persona_id"]
        u_data, u_cases, red_c, yel_c = _build_user_data(u, dim_name_map, mode_name_map, rule_engine, cap_reg)
        users_payload[uid] = u_data
        triage_cases.extend(u_cases)
        e4_mark = " · E4" if u.get("e4_enabled") else ""
        sev_mark = f" · 红{red_c}" if red_c else (f" · 黄{yel_c}" if yel_c else " · ✓")
        tab_btns.append(
            f"<button class='tab-btn' data-lavish-ui='true' data-tab='{_esc(uid)}'>{_esc(uid)} "
            f"<span class='tab-cnt'>{len(u_cases)}题{e4_mark}{sev_mark}</span></button>"
        )
        empty_panels.append(f"<section class='tab-panel' id='panel-{_esc(uid)}'></section>")

    triage_cases.sort(key=lambda c: (SEV_ORDER.get(c["audit"]["severity"], 2), c["uid"], c["case_id"]))
    red_tot = sum(1 for c in triage_cases if c["audit"]["severity"] == "red")
    yel_tot = sum(1 for c in triage_cases if c["audit"]["severity"] == "yellow")

    wb_data = {
        "users": users_payload,
        "userOrder": [u["persona_id"] for u in users],
        "triageOrder": [c["case_id"] for c in triage_cases],
        "mosConfig": (cfg.get("business_rules") or {}).get("mos") or {},
    }

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="parchment">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{_esc(run_id)} · 混合记忆数据展示与质检工作台</title>
<style>{WORKBENCH_CSS}</style>
</head>
<body>
<header class="topbar">
  <div class="brand"><code>{_esc(run_id)}</code> · 混合记忆数据展示与质检工作台</div>
  <div class="top-actions">
    <span class="kb-hint">快捷键：J/K 切题 · 1 通过 · 2 问题 · E 证据链</span>
    <button class="btn" id="themeBtn" data-lavish-ui="true">切换 GitHub 主题</button>
    <button class="btn btn-primary" id="copyNotesBtn" data-lavish-ui="true">复制分类问题清单</button>
  </div>
</header>
<nav class="step-bar">
  <button class="tab-btn active" data-lavish-ui="true" data-tab="architecture">构造与质检总览</button>
  <button class="tab-btn" data-lavish-ui="true" data-tab="config">配置文件与 MOS <span class="tab-cnt">{len(user_plans)}人配单</span></button>
  <button class="tab-btn" data-lavish-ui="true" data-tab="coverage">维度覆盖统计 <span class="tab-cnt">{run_summary['covered_modes_count']}模式</span></button>
  <button class="tab-btn" data-lavish-ui="true" data-tab="triage">审核队列（红黄绿优先） <span class="tab-cnt">红{red_tot} / 黄{yel_tot}</span></button>
  {''.join(tab_btns)}
</nav>
<main>
  <section class="tab-panel active" id="panel-architecture">{_render_overview_tab(cfg)}</section>
  <section class="tab-panel" id="panel-config">{_render_config_tab(cfg, user_plans)}</section>
  <section class="tab-panel" id="panel-coverage">{_render_coverage_tab(users, qc_report, run_summary, registry)}</section>
  <section class="tab-panel" id="panel-triage">{_render_triage_tab(triage_cases)}</section>
  {''.join(empty_panels)}
</main>
<script id="wb-data" type="application/json">{_safe_json_for_script(wb_data)}</script>
<script>{WORKBENCH_JS_TEMPLATE.replace('__RUN_ID__', _esc(run_id))}</script>
</body>
</html>
"""
    out_path = dashboard_root / "runs" / run_id / "qa_workbench.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".html.tmp")
    tmp.write_text(html_doc, encoding="utf-8")
    tmp.replace(out_path)
    logger.info("Generated lazy QA workbench -> %s (red=%d, yellow=%d, total=%d)", out_path, red_tot, yel_tot, len(triage_cases))
    return out_path
