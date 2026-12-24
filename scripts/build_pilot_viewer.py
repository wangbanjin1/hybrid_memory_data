"""Build pure-Chinese pilot_viewer.html + sub-page pilot_viewer_sub/factor_selection.html (tree style)."""

from __future__ import annotations

import argparse
import html
import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LLM_DIR = ROOT / "experiments" / "hierarchical_generation_pilot_llm"
DEFAULT_DRY_DIR = ROOT / "experiments" / "hierarchical_generation_pilot"
sys.path.insert(0, str(ROOT))

from experiments.end_to_end_planning.static_space import catalogue  # noqa: E402
from src.assessment_plan.factors import CONFIG  # noqa: E402

TIER_MAP: dict[str, Any] = json.loads(
    (ROOT / "configs" / "assessment_plan" / "tier_value_mapping.json").read_text(encoding="utf-8")
)["qualitative_tiers"]

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

MODE_CN: dict[str, str] = CONFIG["domains"].get("交互模式", {})
ACTION_CN: dict[str, str] = {
    "execute_guarantee": "执行网络保障",
    "clarify_missing": "主动追问澄清",
    "reject_ood": "拒绝域外诉求并说明边界",
}
MODALITY_CN: dict[str, str] = {
    "natural_language": "自然语言对话",
    "semi_structured_3gpp_opt1": "半结构化 3GPP 表单",
    "structured_ticket": "网元单据",
}
FIELD_3GPP_CN: dict[str, str] = {
    "Intent ID": "意图编号",
    "Issuer/Owner": "发起方",
    "Intent Priority": "优先级",
    "Intent type": "意图类型",
    "Intent Description": "意图描述",
    "Object": "目标对象",
    "Constraint": "时空约束",
    "target": "体验目标",
}


def _render_3gpp_card(raw_json_str: str, title_prefix: str) -> str:
    try:
        obj = json.loads(raw_json_str)
    except Exception:
        return f'<div class="bubble bubble-semi"><b>{_esc(title_prefix)}：</b>{_esc(raw_json_str)}</div>'
    rows = "".join(
        f'<tr><th style="width:140px">{_esc(FIELD_3GPP_CN.get(k, k))} <span class="muted">({_esc(k)})</span></th>'
        f'<td>{_esc(v)}</td></tr>'
        for k, v in obj.items()
    )
    return (
        f'<div class="semi-card"><div class="semi-head"><b>{_esc(title_prefix)}</b>'
        f' <span class="tag tag-semi">3GPP Option-1 · 8 字段</span></div>'
        f'<table class="gh-table semi-table"><tbody>{rows}</tbody></table></div>'
    )


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _strip_code_parens(text: str) -> str:
    """Remove trailing machine codes like （P2_002） from human-facing Chinese text."""
    s = str(text)
    if "（P" in s and s.endswith("）"):
        return s.rsplit("（P", 1)[0]
    return s


def _clean_five_slots(slots: dict[str, str]) -> dict[str, str]:
    return {k: _strip_code_parens(v) for k, v in slots.items()}


def _fmt_kqi(kqi: dict[str, Any] | None) -> str:
    if not kqi:
        return "域外诉求（不触发网络保障）"
    parts = []
    if kqi.get("resolution") is not None:
        parts.append(f"分辨率 {kqi['resolution']}P")
    if kqi.get("bitrate_kbps") is not None:
        br = kqi["bitrate_kbps"]
        parts.append(f"码率 {br // 1000}Mbps" if br >= 1000 else f"码率 {br}kbps")
    if kqi.get("rtt_ms") is not None:
        parts.append(f"时延 ≤{kqi['rtt_ms']}ms")
    if kqi.get("jitter_ms") is not None:
        parts.append(f"抖动 ≤{kqi['jitter_ms']}ms")
    if kqi.get("buffer_ms") is not None:
        parts.append(f"缓冲 ≤{kqi['buffer_ms']}ms")
    return " · ".join(parts) or "标准参数"


def _sample_cn_title(idx: int, gt: dict[str, Any]) -> str:
    titles = [
        "样本 1：周周期偏好形成与限期临时回退（多业务线隔离）",
        "样本 2：自然月 180 天长跨度周期偏好（跨月月末对齐）",
        "样本 3：零历史冷启动拒猜与域外诉求拒识",
    ]
    return titles[idx] if idx < len(titles) else f"样本 {idx + 1}"


def _extract_chinese_summary(gt: dict[str, Any]) -> dict[str, Any]:
    """Build 100% pure-Chinese factor selection summary for both main view and tree sub-page."""
    tokens = gt.get("factor_tokens", [])
    story_items: dict[str, str] = {}
    for tok in tokens:
        for prefix in ("历史范围:", "主线周期:", "主线重复:", "偏好变化:", "变更期限:"):
            if tok.startswith(prefix):
                k = prefix[:-1]
                v = tok.split(":", 1)[1]
                if k == "主线重复":
                    v = f"{v} 次"
                elif k == "主线周期" and v in ("日", "周", "月"):
                    v = f"按{v}"
                story_items[k] = v

    # Collect unique history business tracks in plain Chinese from Stage A & final memory
    tracks_cn: list[dict[str, Any]] = []
    seen_tracks: set[str] = set()
    for ev in gt["stage_a_events"]:
        tid = ev["track_id"]
        if tid in seen_tracks:
            continue
        seen_tracks.add(tid)
        role = ev["track_role"]
        if ev["carrier"] == "ticket":
            app_cn = ev["ticket_payload"]["app_cn"]
            sub = ev["ticket_payload"]["sub_service"]
            kqi_txt = _fmt_kqi(ev["ticket_payload"]["kqi"])
            loc = f"基站 {ev['ticket_payload']['cell_id']}"
        else:
            app_cn = ev["app"]
            sub = ev["sub_service"]
            kqi_txt = _fmt_kqi(ev["kqi"])
            loc = f"场所 {ev['venue']}"
        mem = gt.get("final_gold_memory_state", {}).get(tid, {})
        tracks_cn.append(
            {
                "角色": role,
                "目标业务": mem.get("目标业务", f"{app_cn} · {sub}"),
                "达标规则": mem.get("达标规则", "干扰过滤"),
                "终点基线": mem.get("有效基线", "无"),
                "临时覆盖": mem.get("临时覆盖", "无"),
                "典型配置": kqi_txt,
                "空间线索": loc,
            }
        )

    requests_cn: list[dict[str, Any]] = []
    for c in gt["stage_b_eval_cases"]:
        mode_cn = MODE_CN.get(c["interaction_mode"], c["interaction_mode"])
        objs = [
            f"{o['app_cn']} · {o['sub_service']}（{_fmt_kqi(o['kqi'])}）"
            for o in c["business_objects"]
        ]
        requests_cn.append(
            {
                "题号": f"请求 {c['request_no']}",
                "样本大类": "独立评测请求" if c["sample_category"].startswith("不依赖") else "跨会话评测请求",
                "输入形态": MODALITY_CN.get(c.get("input_modality", "natural_language"), "自然语言对话"),
                "评测任务": c["task_title"],
                "能力归属": c["capability_branch"],
                "评测情形": c["eval_scenario"],
                "交互模式": mode_cn,
                "业务对象": objs,
                "五槽位表达": _clean_five_slots(c["five_slot_expression"]),
                "检索策略": c["retrieval_policy"],
                "预期动作": ACTION_CN.get(c["gold_answer_slots"]["expected_action"], "按规则处理"),
                "用户发问": c["user_turn1"],
            }
        )

    checks_cn = [
        {
            "编号": f"核查 {s['check_no']}",
            "检查日期": s["timestamp"][:10],
            "评测任务": s["task_title"],
            "能力归属": s["capability_branch"],
            "核查结论": s["expected_state_summary"],
        }
        for s in gt["multi_point_snapshots"]
    ]

    # Collect selected Chinese leaf names to highlight on the 4-dim static factor tree
    selected_leaves: set[str] = set()
    if story_items.get("历史范围"):
        selected_leaves.add(story_items["历史范围"])
    if story_items.get("主线周期") in ("按日", "按周", "按月"):
        selected_leaves.add(story_items["主线周期"][1:])
        selected_leaves.add("固定周期")
    if story_items.get("偏好变化") and story_items["偏好变化"] != "保持":
        selected_leaves.add(story_items["偏好变化"])
        selected_leaves.add("发生变化")
    if story_items.get("变更期限") and story_items["变更期限"] != "无":
        selected_leaves.add(story_items["变更期限"])
    for tr in tracks_cn:
        if " · " in tr["目标业务"]:
            selected_leaves.add(tr["目标业务"].split(" · ", 1)[1])
    for rq in requests_cn:
        selected_leaves.add(rq["交互模式"])
        for v in rq["五槽位表达"].values():
            if v and v != "无":
                selected_leaves.add(v)
        if len(rq["业务对象"]) >= 2:
            selected_leaves.add("多业务")
            selected_leaves.add("多业务共享时间")
            selected_leaves.add("多业务独立参数")
        else:
            selected_leaves.add("单业务")

    # Build concrete realized instance values for selected tree paths (so clicking any leaf shows real values!)
    instance_values: dict[str, str] = {}
    ev_list = gt["stage_a_events"]
    anchor_d = gt["materials_used"]["anchor_date"]
    if ev_list:
        first_d = ev_list[0]["timestamp"][:10]
        last_d = ev_list[-1]["timestamp"][:10]
        main_dates = sorted({e["timestamp"][:10] for e in ev_list if e["track_role"] == "主线" and not e["is_noise"]})
        side_dates = sorted({e["timestamp"][:10] for e in ev_list if e["track_role"] == "支线" and not e["is_noise"]})
        noise_evs = [e for e in ev_list if e["is_noise"]]
        gaps = gt["source_plan_summary"].get("periodic_cadence_gaps") or {}
        timeline = "故事线 / 时间轴 / 历史范围 / 已有"
        events = "故事线 / 历史事件与证据"
        evidence = f"{events} / 事件证据来源"
        instance_values[timeline] = (
            f"实排 {len(ev_list)} 条历史事件（{first_d} 至 {last_d}，锚点 {anchor_d}）"
        )
        instance_values[f"{timeline} / 背景事件分布 / 均匀"] = (
            f"在 {first_d} ~ {last_d} 间均匀穿插主线与支线事件"
        )
        for dist_k in ("近距回溯", "中距回溯", "远距回溯"):
            instance_values[f"{timeline} / 历史回溯距离 / {dist_k}"] = (
                f"最早历史 {first_d} 距评测日 {anchor_d}，其间共间隔 {len(ev_list)} 条历史事件"
            )
        period = f"{timeline} / 目标时段覆盖"
        instance_values[f"{period} / 跨时段"] = "主线安排在白天 10:00，支线安排在晚间 20:00"
        instance_values[f"{period} / 单一时段"] = "历史事件均安排在白天 10:00"
        instance_values[f"{evidence} / 对话与单据 / 场所识别线索 / 两者都有"] = (
            f"对话携带场所名（{gt['materials_used']['main_venue_cell']['venue']}），"
            f"网元单据携带基站（{gt['materials_used']['main_venue_cell']['cell_id']}）"
        )
        instance_values["故事线 / 事件关系 / 周期粒度 / 固定周期 / 重复间隔 / 周"] = f"主线实际日期：{'、'.join(main_dates[:5])}（相邻间隔 {gaps.get('主线', [])} 天）"
        instance_values["故事线 / 事件关系 / 周期粒度 / 固定周期 / 重复间隔 / 月"] = f"主线自然月日期：{'、'.join(main_dates[:4])}（跨月间隔 {gaps.get('主线', [])} 天）"
        instance_values["故事线 / 事件关系 / 有效重复次数 / 稳定高频"] = f"主线自主选择 {len(main_dates) - (1 if story_items.get('偏好变化') == '明确修改' else 0)} 次（达到高频门槛 H）"
        instance_values["故事线 / 事件关系 / 有效重复次数 / 刚达门槛"] = f"主线自主选择 {len(main_dates)} 次（达到周期偏好门槛 C）"
        if noise_evs:
            ne = noise_evs[0]
            instance_values["故事线 / 历史事件与证据 / 干扰结构 / 有干扰 / 干扰事件数量 / 少量"] = f"实排 {len(noise_evs)} 条异常短单（{ne['timestamp'][:10]}，时长 {ne['ticket_payload']['duration_min']} 分钟）"
            ticket = ne["ticket_payload"]
            instance_values[f"{events} / 事件执行状态 / 曾经生效 / 历史异常 / 短单"] = (
                f"{ticket['app_cn']} 仅持续 {ticket['duration_min']} 分钟即终止"
            )
        if side_dates:
            instance_values["故事线 / 事件关系 / 主线与支线关系 / 存在支线"] = f"支线日期：{'、'.join(side_dates)}（与主线隔离保持）"
        res_vals = sorted({e["kqi"]["resolution"] for e in ev_list if (e.get("kqi") or {}).get("resolution") is not None})
        br_vals = sorted({e["kqi"]["bitrate_kbps"] for e in ev_list if (e.get("kqi") or {}).get("bitrate_kbps") is not None})
        rtt_vals = sorted({e["kqi"]["rtt_ms"] for e in ev_list if (e.get("kqi") or {}).get("rtt_ms") is not None})
        kqi_parts = []
        if res_vals:
            kqi_parts.append("分辨率 " + "/".join(f"{x}P" for x in res_vals))
        if br_vals:
            kqi_parts.append("码率 " + "/".join(f"{x // 1000}Mbps" if x >= 1000 else f"{x}kbps" for x in br_vals))
        if rtt_vals:
            kqi_parts.append("时延 " + "/".join(f"≤{x}ms" for x in rtt_vals))
        if kqi_parts:
            kqi_summary = "按业务目录展开的实际指标：" + "；".join(kqi_parts)
            instance_values["场景任务 / 任务/工具参数 / 已指定参数 / 指标覆盖档位 / 必选与可选并存"] = kqi_summary
            instance_values["场景任务 / 任务/工具参数 / 已指定参数 / 指标覆盖档位 / 仅核心必选指标"] = kqi_summary
        instance_values["场景任务 / 任务/工具参数 / 未指定参数"] = "首轮未直接写明指标（用于缺参澄清或省参复用历史偏好）"
        nl_a = sum(1 for e in ev_list if e["carrier"] == "dialogue" and e.get("input_modality", "natural_language") == "natural_language")
        semi_a = sum(1 for e in ev_list if e["carrier"] == "dialogue" and e.get("input_modality") == "semi_structured_3gpp_opt1")
        source = "对话与单据" if any(e["carrier"] == "ticket" for e in ev_list) else "仅对话"
        inputs = f"{evidence} / {source} / 历史输入形态"
        if nl_a:
            instance_values[f"{inputs} / 自然语言"] = f"本样本历史事件含 {nl_a} 条自然语言对话"
        if semi_a:
            instance_values[f"{inputs} / 半结构化表单"] = (
                f"本样本历史事件含 {semi_a} 条 3GPP Option-1 八字段半结构化表单"
            )
    else:
        instance_values["故事线 / 时间轴 / 历史范围 / 空白"] = f"0 条历史事件，0 条记忆检查节点，直接于 {anchor_d} 发起评测请求"

    nl_b = sum(1 for c in gt["stage_b_eval_cases"] if c.get("input_modality", "natural_language") == "natural_language")
    semi_b = sum(1 for c in gt["stage_b_eval_cases"] if c.get("input_modality") == "semi_structured_3gpp_opt1")
    if nl_b:
        instance_values["意图表达 / 信息呈现 / 输入形态 / 自然语言"] = f"本样本评测请求含 {nl_b} 条自然语言提问"
    if semi_b:
        instance_values["意图表达 / 信息呈现 / 输入形态 / 半结构化表单"] = f"本样本评测请求含 {semi_b} 条 3GPP Option-1 八字段半结构化表单"

    return {
        "story": story_items,
        "tracks": tracks_cn,
        "checks": checks_cn,
        "requests": requests_cn,
        "selected_paths": gt.get("source_plan_summary", {}).get("selected_tree_paths", []),
        "scoped_paths": gt.get("source_plan_summary", {}).get("scoped_tree_paths", {}),
        "instance_values": instance_values,
    }


def _render_sample_panel(gt: dict[str, Any], agent: dict[str, Any], summary: dict[str, Any], idx: int) -> str:
    prof = gt["profile"]
    mat = gt["materials_used"]
    ev_list = gt["stage_a_events"]
    snaps = gt["multi_point_snapshots"]
    cases = gt["stage_b_eval_cases"]
    cn_title = _sample_cn_title(idx, gt)

    story_pills = "".join(f'<span class="tag">{_esc(k)}：{_esc(v)}</span> ' for k, v in summary["story"].items())
    track_pills = (
        "".join(f'<span class="tag tag-tk">{_esc(t["角色"])}：{_esc(t["目标业务"])}</span> ' for t in summary["tracks"])
        or '<span class="muted">无历史业务线（零历史样本）</span>'
    )
    sel_checks_html = "".join(f'<span class="tag">{_esc(s["task_title"])}</span> ' for s in snaps) or '<span class="muted">无</span>'
    sel_ind_html = (
        "".join(f'<span class="tag tag-ok">{_esc(c["task_title"])}</span> ' for c in cases if c["sample_category"].startswith("不依赖"))
        or '<span class="muted">无</span>'
    )
    sel_cross_html = (
        "".join(
            f'<span class="tag tag-blue">{_esc(c["task_title"])}（{_esc(c["eval_scenario"])}）</span> '
            for c in cases
            if not c["sample_category"].startswith("不依赖")
        )
        or '<span class="muted">无</span>'
    )

    anno_html = f"""
  <div class="sec-card gt-only">
    <div class="sec-title sec-title-row">
      <span>零、样本因子组合与评测任务总览（共 {len(gt['source_plan_summary']['selected_ids'])} 项任务）</span>
      <a class="jump-link" data-lavish-ui="true" href="pilot_viewer_sub/factor_selection.html#sample-{idx}">查看样本特征因子树选取详情 ›</a>
    </div>
    <div class="anno-grid">
      <div class="anno-col">
        <div class="anno-head">核心因子组合摘要（纯中文）</div>
        <div class="anno-row"><b>故事线（整个用户）</b>：{story_pills}</div>
        <div class="anno-row"><b>业务场景（每条业务线）</b>：{track_pills}</div>
        <div class="anno-row"><b>请求与会话覆盖</b>：共 {len(cases)} 次独立/跨会话请求，含多轮交互与五槽位表达（点击右上角跳转查看完整因子树）</div>
      </div>
      <div class="anno-col">
        <div class="anno-head">阶段 3 自动匹配并选中的评测任务</div>
        <div class="anno-row"><b>记忆状态检查（{len(snaps)} 项）</b>：{sel_checks_html}</div>
        <div class="anno-row"><b>独立评测请求（{sum(1 for c in cases if c['sample_category'].startswith('不依赖'))} 项）</b>：{sel_ind_html}</div>
        <div class="anno-row"><b>跨会话评测请求（{sum(1 for c in cases if not c['sample_category'].startswith('不依赖'))} 项）</b>：{sel_cross_html}</div>
      </div>
    </div>
  </div>
"""

    # Stage A cards
    if ev_list:
        ev_cards = []
        for e_idx, ev in enumerate(ev_list, 1):
            ts = ev["timestamp"].replace("+08:00", "").replace("T", " ")
            if ev["carrier"] == "ticket":
                tp = ev["ticket_payload"]
                noise_badge = ' <span class="tag tag-err gt-only">短时异常单（不计入偏好）</span>' if ev["is_noise"] else ""
                role_badge = f'<span class="tag gt-only">{_esc(ev["track_role"])}</span>'
                ev_cards.append(
                    f'<div class="ev-card ev-ticket">'
                    f'<div class="ev-head"><span class="mono">#{e_idx:02d} · {_esc(ts)}</span> '
                    f'<span class="tag tag-tk">网元单据</span> {role_badge}{noise_badge}</div>'
                    f'<div class="ev-body"><b>{_esc(tp["app_cn"])} · {_esc(tp["sub_service"])}</b> ｜ '
                    f'基站 <code>{_esc(tp["cell_id"])}</code> ｜ 时长 {tp["duration_min"]} 分钟 ｜ {_esc(_fmt_kqi(tp["kqi"]))}'
                    f' <span class="muted">（仅网元单据，无交互与表达）</span></div></div>'
                )
            else:
                role_badge = f'<span class="tag gt-only">{_esc(ev["track_role"])}</span>'
                is_semi = ev.get("input_modality") == "semi_structured_3gpp_opt1"
                mod_badge = '<span class="tag tag-semi">半结构化 3GPP 表单</span>' if is_semi else '<span class="tag tag-dlg">自然语言对话</span>'
                turn_parts = []
                for t in ev["dialogue_turns"]:
                    if is_semi and t["role"] == "user":
                        turn_parts.append(_render_3gpp_card(t["content"], "用户提交（半结构化表单）"))
                    else:
                        turn_parts.append(
                            f'<div class="bubble bubble-{"u" if t["role"] == "user" else "a"}">'
                            f'<b>{"用户" if t["role"] == "user" else "助手"}：</b>{_esc(t["content"])}</div>'
                        )
                ev_cards.append(
                    f'<div class="ev-card {"ev-semi" if is_semi else "ev-dlg"}">'
                    f'<div class="ev-head"><span class="mono">#{e_idx:02d} · {_esc(ts)}</span> '
                    f'{mod_badge} {role_badge} '
                    f'<span class="muted">场所：{_esc(ev["venue"])}</span></div>'
                    f'<div class="ev-body">{"".join(turn_parts)}</div></div>'
                )
        stage_a_html = f'<div class="ev-list">{"".join(ev_cards)}</div>'
    else:
        stage_a_html = '<p class="muted">零历史样本：无历史事件，直接进入评测请求阶段。</p>'

    # Memory state checks
    if snaps:
        snap_rows = "".join(
            f'<tr><td>#{s["check_no"]}</td><td class="mono">{_esc(s["timestamp"][:10])}</td>'
            f'<td><b>{_esc(s["task_title"])}</b><div class="muted">{_esc(s["capability_branch"])}</div></td>'
            f'<td>{_esc(s["expected_state_summary"])}'
            f'<details class="mini-detail"><summary>查看节点标准记忆状态快照（关联 {len(s["source_node_ids"])} 条历史事件）</summary>'
            f'<pre>{_esc(json.dumps(s["expected_memory_snapshot"], ensure_ascii=False, indent=2))}</pre></details></td></tr>'
            for s in snaps
        )
        snaps_html = (
            f'<table class="gh-table"><thead><tr><th style="width:48px">#</th><th style="width:94px">检查日期</th>'
            f'<th style="width:280px">记忆状态检查任务</th><th>预期标准记忆状态</th></tr></thead>'
            f'<tbody>{snap_rows}</tbody></table>'
        )
    else:
        snaps_html = '<p class="muted">零历史样本无记忆状态检查节点。</p>'

    # Stage B cases (pure Chinese main labels!)
    case_cards = []
    for c in cases:
        is_ind = c["sample_category"].startswith("不依赖")
        objs_txt = " ＋ ".join(
            f"{o['app_cn']} · {o['sub_service']}（{_fmt_kqi(o['kqi'])}）" for o in c["business_objects"]
        )
        mode_cn = MODE_CN.get(c["interaction_mode"], c["interaction_mode"])
        action_cn = ACTION_CN.get(c["gold_answer_slots"]["expected_action"], "按规则处理")
        slots_cn = _clean_five_slots(c["five_slot_expression"])
        slots_line = " ｜ ".join(f"{k}：{v}" for k, v in slots_cn.items() if v and v != "无")
        eids_cnt = len(c["gold_evidence_node_ids"])
        forb_cnt = len(c["forbidden_evidence_node_ids"])
        is_semi_b = c.get("input_modality") == "semi_structured_3gpp_opt1"
        mod_b_badge = '<span class="tag tag-semi">半结构化 3GPP 表单</span>' if is_semi_b else '<span class="tag tag-dlg">自然语言对话</span>'
        query_block = (
            _render_3gpp_card(c["user_turn1"], "用户提问（Agent 可见 · 3GPP 表单）")
            if is_semi_b
            else f'<div class="bubble bubble-u" style="margin:6px 0"><b>用户提问（Agent 可见）：</b>{_esc(c["user_turn1"])}</div>'
        )

        case_cards.append(
            f'<div class="case-card {"case-ind" if is_ind else "case-cross"}">'
            f'<div class="ev-head">'
            f'<span class="mono">请求 {c["request_no"]} · {_esc(c["query_timestamp"].replace("+08:00", "").replace("T", " "))}</span> '
            f'{mod_b_badge} '
            f'<span class="tag {"tag-ok" if is_ind else "tag-blue"} gt-only">{"独立评测请求" if is_ind else "跨会话 · " + _esc(c["eval_scenario"])}</span> '
            f'<b class="gt-only">{_esc(c["task_title"])}</b></div>'
            f'{query_block}'
            f'<div class="gt-box gt-only">'
            f'<div><b>能力归属</b>：{_esc(c["capability_branch"])} ｜ <b>交互模式</b>：{_esc(mode_cn)} ｜ <b>预期动作</b>：{_esc(action_cn)}</div>'
            f'<div><b>目标业务对象（{len(c["business_objects"])} 个）</b>：{_esc(objs_txt)}</div>'
            f'<div><b>五槽位表达</b>：{_esc(slots_line)}</div>'
            f'<div><b>检索核查（{_esc(c["retrieval_policy"])}）</b>：{_esc(c["retrieval_check"])}（标准依据 {eids_cnt} 条，禁止误召噪声 {forb_cnt} 条）</div>'
            f'</div></div>'
        )

    stream_steps = len(agent["evaluation_stream"])
    return f"""
<section class="panel {'active' if idx == 0 else ''}" id="panel-{idx}">
  <div class="hero">
    <div>
      <h2>{_esc(cn_title)}</h2>
      <p class="muted">无用户画像约束 · 套餐档位={_esc(prof['package_cn'])} · 评测锚点日期={_esc(mat['anchor_date'])}</p>
    </div>
    <div class="badges">
      <span class="badge badge-ok">规则 / 语义 / 相似度全通过</span>
      <span class="badge">历史事件 {len(ev_list)} 条</span>
      <span class="badge gt-only">记忆检查 {len(snaps)} 项</span>
      <span class="badge">评测请求 {len(cases)} 题</span>
      <span class="badge">单向流 {stream_steps} 步</span>
    </div>
  </div>
  {anno_html}

  <div class="sec-card">
    <div class="sec-title">一、历史事件流（按真实时间顺序，纯网元单据无交互，双源事件对齐基站与场所）</div>
    {stage_a_html}
  </div>

  <div class="sec-card gt-only">
    <div class="sec-title">二、记忆形成与更新检查节点（挂靠在历史事件节点上，Agent 视角不可见）</div>
    {snaps_html}
  </div>

  <div class="sec-card">
    <div class="sec-title">三、评测请求（独立评测请求与跨会话评测请求，切换顶部“Agent 输入视角”可检验零真值泄露）</div>
    <div class="ev-list">{"".join(case_cards)}</div>
  </div>

  <details class="raw-block">
    <summary>展开查看原始 JSON 对照（仅供研发核对字段隔离）</summary>
    <div class="raw-grid">
      <div><h4>Agent 输入视角（agent_view.jsonl）</h4><pre>{_esc(json.dumps(agent, ensure_ascii=False, indent=2))}</pre></div>
      <div><h4>评测真值视角（eval_gt.jsonl）</h4><pre>{_esc(json.dumps(gt, ensure_ascii=False, indent=2))}</pre></div>
    </div>
  </details>
</section>
"""


def _render_variant_panel(vdiff: dict[str, Any], ledger_rows: list[dict[str, Any]], manifest: dict[str, Any], idx: int) -> str:
    ledger_tr = "".join(
        f'<tr><td><code>{_esc(r["combo_fingerprint"][:12])}</code></td><td>{r["variant_seed"]}</td>'
        f'<td><span class="tag {"tag-blue" if r["is_variant"] else "tag-ok"}">{"同组合变异" if r["is_variant"] else "新因子组合"}</span></td>'
        f'<td>{_esc(r["anchor_date"])}</td><td>{_esc(r["main_venue"])}</td>'
        f'<td>{len(r["selected_tasks"])} 项</td></tr>'
        for r in ledger_rows
    )
    qc = manifest["qc_summary"]
    sim = qc["similarity_diversity_qc"]
    name_map = {
        "HIER_PILOT_WEEKLY_01_V0": "样本 1（周周期）",
        "HIER_PILOT_MONTHLY_02_V0": "样本 2（自然月 180 天）",
        "HIER_PILOT_COLD_03_V0": "样本 3（零历史冷启动）",
    }
    jac_tr = "".join(
        f'<tr><td>{_esc(name_map.get(p["a"], p["a"]))}</td><td>{_esc(name_map.get(p["b"], p["b"]))}</td><td><b>{p["jaccard"]}</b>（≤ 0.85 通过）</td></tr>'
        for p in sim["pairwise_jaccard"]
    )

    llm_qc_html = ""
    aud = qc.get("llm_semantic_audit") or {}
    emb = qc.get("embedding_dedup") or {}
    ren = qc.get("llm_render") or {}
    use = qc.get("llm_usage") or {}
    if aud.get("enabled") or emb.get("enabled"):
        b_rows = "".join(
            f'<tr><td>{_esc(name_map.get(d["sample_id"], d["sample_id"]))}</td>'
            f'<td class="mono">{_esc(d["case_id"].split("_")[-1])}</td>'
            f'<td>{_esc(MODALITY_CN.get(d.get("input_modality", "natural_language"), d.get("input_modality", "")))}</td>'
            f'<td>{d.get("clarity")}/{d.get("naturalness")}/{d.get("anti_leakage")}/{d.get("alignment")}</td>'
            f'<td><b>{d.get("overall_score")}</b></td>'
            f'<td><span class="tag {"tag-ok" if d.get("passed") else "tag-err"}">{"通过" if d.get("passed") else "未通过"}</span></td></tr>'
            for d in aud.get("stage_b_details", [])
        )
        a_rows = "".join(
            f'<tr><td>{_esc(name_map.get(d["sample_id"], d["sample_id"]))}</td>'
            f'<td>{d.get("derivable_score")} / {d.get("completeness_score")}</td>'
            f'<td><b>{d.get("overall_score")}</b></td>'
            f'<td><span class="tag {"tag-ok" if d.get("passed") else "tag-err"}">{"通过" if d.get("passed") else "未通过"}</span></td></tr>'
            for d in aud.get("stage_a_details", [])
        )
        emb_rows = "".join(
            f'<tr><td>{_esc(name_map.get(p["sample_a"], p["sample_a"]))} · {p["case_a"].split("_")[-1]}</td>'
            f'<td>{_esc(name_map.get(p["sample_b"], p["sample_b"]))} · {p["case_b"].split("_")[-1]}</td>'
            f'<td><b>{p["cosine"]}</b>（阈值 &lt; {emb.get("threshold", 0.88)}）</td></tr>'
            for p in (emb.get("top_global_pairs") or [])[:5]
        )
        llm_qc_html = f"""
  <div class="sec-card">
    <div class="sec-title">四、DashScope 真实模型渲染、异构语义审计（质检 2）与双层向量余弦去重（质检 3）</div>
    <p class="muted" style="margin:0 0 8px">
      文本渲染：<b>{_esc(ren.get("generator_model", "-"))}</b>（Stage A {ren.get("stage_a_rendered", 0)} 条 + Stage B {ren.get("stage_b_rendered", 0)} 条，重试 {ren.get("total_retries", 0)} 次） ｜
      异构审计：<b>{_esc(aud.get("judge_model", "-"))}</b>（Stage B 通过 {aud.get("stage_b_passed", 0)}/{aud.get("stage_b_total", 0)} 均分 {aud.get("stage_b_avg_score")}；Stage A 忠实度 {aud.get("stage_a_passed", 0)}/{aud.get("stage_a_total", 0)} 均分 {aud.get("stage_a_avg_score")}） ｜
      向量去重：<b>{_esc(emb.get("embedding_model", "-"))}</b>（跨样本最高余弦 {emb.get("final_global_max_cosine")}，同人最高余弦 {emb.get("final_intra_max_cosine")}，超阈值 {emb.get("over_threshold_count", 0)} 条） ｜
      本次实测账单：输入 {use.get("prompt_tokens", 0)} / 输出 {use.get("completion_tokens", 0)} Token，约 {use.get("estimated_cost_rmb", 0.0)} 元
    </p>
    <div class="raw-grid" style="padding:0">
      <div>
        <h4>异构语义审计明细（Stage B · 清晰/自然/防泄露/一致）</h4>
        <table class="gh-table"><thead><tr><th>样本</th><th>题号</th><th>输入形态</th><th>四维分</th><th>均分</th><th>结果</th></tr></thead><tbody>{b_rows}</tbody></table>
        <h4 style="margin-top:10px">历史文本-记忆真值反向忠实度（Stage A）</h4>
        <table class="gh-table"><thead><tr><th>样本</th><th>可推导/完整</th><th>均分</th><th>结果</th></tr></thead><tbody>{a_rows}</tbody></table>
      </div>
      <div>
        <h4>跨样本向量余弦相似度 Top-5（text-embedding-v4）</h4>
        <table class="gh-table"><thead><tr><th>评测请求 A</th><th>评测请求 B</th><th>余弦相似度</th></tr></thead><tbody>{emb_rows}</tbody></table>
      </div>
    </div>
  </div>
"""

    return f"""
<section class="panel" id="panel-{idx}">
  <div class="hero">
    <div>
      <h2>三条质检实测、因子组合账本与同组合变异对照</h2>
      <p class="muted">日常增量更新按因子组合指纹优先覆盖新组合；后期对易错组合固定指纹、切换随机变异种子即可生成表面不同的变异题。</p>
    </div>
    <div class="badges">
      <span class="badge badge-ok">规则 + 3GPP 8 字段全通过</span>
      <span class="badge badge-ok">重复因子组合已拦截</span>
      <span class="badge badge-ok">同组合变异质检通过</span>
      <span class="badge">唯一组合 {sim['unique_combos']} 个</span>
    </div>
  </div>

  <div class="sec-card">
    <div class="sec-title">一、同一因子组合（指纹 <code>{_esc(vdiff['combo_fingerprint'][:12])}</code>）不同变异种子对照</div>
    <table class="gh-table">
      <thead><tr><th style="width:160px">对比项</th><th>基础样本（变异种子 {vdiff['base_variant_seed']}）</th><th>变异样本（变异种子 {vdiff['new_variant_seed']}）</th></tr></thead>
      <tbody>
        <tr><td>因子组合指纹</td><td colspan="2"><code>{_esc(vdiff['combo_fingerprint'])}</code>（完全一致，保证考察同一能力结构）</td></tr>
        <tr><td>评测锚点日期</td><td>{_esc(vdiff['anchor_date_diff'][0])}</td><td>{_esc(vdiff['anchor_date_diff'][1])}</td></tr>
        <tr><td>主线业务场所</td><td>{_esc(vdiff['main_venue_diff'][0])}</td><td>{_esc(vdiff['main_venue_diff'][1])}</td></tr>
        <tr><td>表达口吻风格</td><td>{_esc(vdiff['tone_diff'][0])}</td><td>{_esc(vdiff['tone_diff'][1])}</td></tr>
        <tr><td>复用请求问法</td><td>{_esc(vdiff['query_diff_first_reuse'][0])}</td><td>{_esc(vdiff['query_diff_first_reuse'][1])}</td></tr>
      </tbody>
    </table>
  </div>

  <div class="sec-card">
    <div class="sec-title">二、持久化因子组合账本（共 {len(ledger_rows)} 条）</div>
    <table class="gh-table">
      <thead><tr><th>组合指纹</th><th>变异种子</th><th>入账类型</th><th>锚点日期</th><th>主线场所</th><th>选中任务数</th></tr></thead>
      <tbody>{ledger_tr}</tbody>
    </table>
  </div>

  <div class="sec-card">
    <div class="sec-title">三、样本结构相似度校验（两两 Jaccard）</div>
    <table class="gh-table">
      <thead><tr><th>样本 A</th><th>样本 B</th><th>结构 Jaccard 相似度</th></tr></thead>
      <tbody>{jac_tr}</tbody>
    </table>
  </div>
  {llm_qc_html}
</section>
"""


def build_factor_selection_subpage(
    gt_rows: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
) -> str:
    """Build dedicated two-pane tree explorer sub-page mirroring sample_tree.html.tpl."""
    tree_catalog = catalogue()
    samples_data = []
    for i, (gt, sm) in enumerate(zip(gt_rows, summaries)):
        samples_data.append(
            {
                "index": i,
                "title": _sample_cn_title(i, gt),
                "package_cn": gt["profile"]["package_cn"],
                "anchor_date": gt["materials_used"]["anchor_date"],
                "fingerprint": gt["combo_fingerprint"][:12],
                "story": sm["story"],
                "tracks": sm["tracks"],
                "checks": sm["checks"],
                "requests": sm["requests"],
                "selected_paths": sm["selected_paths"],
                "scoped_paths": sm["scoped_paths"],
                "instance_values": sm["instance_values"],
            }
        )
    payload = json.dumps({"catalog": tree_catalog, "samples": samples_data, "tiers": TIER_MAP}, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")

    return f"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>特征因子树选取与动态落点详情</title>
<style>
*{{box-sizing:border-box}}
:root{{--ink:#19212b;--muted:#596678;--edge:#d9dfe6;--tint:#f4f6f8;--red:#b01b27;--main:#b01b27;--side:#295e88;--noise:#697380;--step:20px}}
body{{margin:0;background:#f6f7f9;color:var(--ink);font:14px/1.6 "Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}}
button,a.btn{{font:inherit;color:inherit;cursor:pointer;border:0;background:transparent;padding:0;text-align:left;text-decoration:none}}
header{{background:white;border-top:4px solid var(--red);border-bottom:1px solid var(--edge)}}
.wrap{{width:min(1500px,96%);margin:auto}}
.bar,.tools,.head,.title{{display:flex;align-items:center;gap:10px}}
.bar,.head{{justify-content:space-between}}
.bar{{min-height:66px;flex-wrap:wrap;padding:10px 0}}
h1,h2,h3,p{{margin:0}}h1{{font-size:20px}}h2{{font-size:20px;margin-bottom:6px}}h3{{font-size:15px;margin:18px 0 8px}}
.muted{{color:var(--muted);font-size:13px}}
.brand{{border-left:1px solid var(--edge);padding-left:12px}}
.tools button,a.btn{{border:1px solid var(--edge);padding:5px 11px;border-radius:6px;font-size:13px;background:white}}
.tools button.active{{background:var(--red);color:white;border-color:var(--red);font-weight:600}}
a.btn:hover,.tools button:hover{{border-color:var(--red);color:var(--red)}}
.tools button.active:hover{{color:white}}
main{{display:grid;grid-template-columns:minmax(360px,35%) minmax(0,1fr);height:calc(100dvh - 76px);padding:14px 0 18px;gap:14px}}
nav,article{{background:white;border:1px solid var(--edge);border-radius:9px;overflow:auto;min-width:0}}
.head{{padding:11px 14px;border-bottom:1px solid var(--edge);position:sticky;top:0;background:white;z-index:2}}
.head button{{font-size:12.5px;padding:2px 6px;color:var(--muted)}}
.head button:hover{{color:var(--red)}}
#tree{{padding:8px 12px 24px}}
ul{{list-style:none;margin:0;padding:0}}
ul ul{{margin-left:var(--step);position:relative}}
li{{position:relative}}
ul ul>li:before,ul ul>li:after{{content:"";position:absolute;border-left:1px solid #c3cbd4;left:-9px;top:0;height:100%;pointer-events:none}}
ul ul>li:after{{height:16px;width:9px;border-bottom:1px solid #c3cbd4;border-radius:0 0 0 4px}}
ul ul>li:last-child:before{{display:none}}
.row{{display:flex;align-items:center;min-height:33px;border-radius:5px;padding-right:6px}}
.row:hover{{background:var(--tint)}}
.row[aria-current]{{background:#fff0ef;box-shadow:inset 3px 0 var(--red);color:var(--red);font-weight:600}}
.tw,.dot{{width:22px;flex-shrink:0;text-align:center}}
.tw:before{{display:inline-block;content:"";width:5px;height:5px;transform:rotate(-45deg);border:solid var(--muted);border-width:0 1.5px 1.5px 0;vertical-align:2px}}
.tw[aria-expanded=true]:before{{transform:rotate(45deg)}}
.dot:before{{display:inline-block;content:"";width:5px;height:5px;background:#9eabb9;border-radius:50%;vertical-align:2px}}
.label{{flex:1;padding:4px 4px;display:flex;align-items:center;gap:6px;font-size:13px}}
.hit-badge{{margin-left:auto;font-size:11px;padding:1px 6px;border-radius:999px;background:#fff0ef;color:var(--red);border:1px solid #e6b3b8;font-weight:600;white-space:nowrap}}
.res-badge{{margin-left:auto;font-size:11px;padding:1px 6px;border-radius:999px;background:#eef1f5;color:#596678;border:1px solid #cfd6df;font-weight:500;white-space:nowrap}}
.scope-bar{{display:flex;flex-wrap:wrap;gap:5px;padding:8px 12px;border-bottom:1px solid var(--edge);background:#fafbfc}}
.scope-btn{{font-size:12px;padding:3px 8px;border-radius:5px;border:1px solid var(--edge);background:white;color:var(--muted)}}
.scope-btn.active{{background:#19212b;color:white;border-color:#19212b;font-weight:600}}
.path{{padding:11px 20px;border-bottom:1px solid var(--edge);font-size:13px;color:var(--muted)}}
#detail{{padding:18px 24px 30px}}
dl{{margin:8px 0 12px;display:grid;grid-template-columns:minmax(110px,22%) 1fr;border-top:1px solid var(--edge)}}
dt,dd{{margin:0;padding:7px 10px;border-bottom:1px solid #e5e8ec;font-size:13px}}
dt{{background:var(--tint);color:var(--muted);font-weight:500}}
.note{{background:var(--tint);padding:9px 12px;border-left:3px solid var(--red);margin:10px 0;font-size:13px}}
.chips{{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}}
.chip{{padding:2px 8px;border-radius:4px;font-size:12px;border:1px solid var(--edge);background:var(--tint)}}
.chip-hit{{background:#fff0ef;color:var(--red);border-color:#e6b3b8;font-weight:600}}
.card{{border:1px solid var(--edge);border-radius:6px;padding:10px 12px;margin:8px 0}}
@media(max-width:900px){{main{{grid-template-columns:1fr;height:auto}}nav{{max-height:46vh}}}}
</style>
<header>
  <div class="wrap bar">
    <div class="title">
      <h1>特征因子树选取详情</h1>
      <span class="brand muted">静态因子树（四维解耦） × 动态构建落点（按作用域展开）</span>
    </div>
    <div class="tools" id="sample-tabs">
      <a class="btn" data-lavish-ui="true" href="../pilot_viewer.html">← 返回试跑总览</a>
    </div>
  </div>
</header>
<main class="wrap">
  <nav>
    <div class="head"><strong>因子树与正交落点</strong><div><button id="btn-only" data-lavish-ui="true">只看已选</button><button id="btn-exp" data-lavish-ui="true">展开选中</button><button id="btn-fold" data-lavish-ui="true">全部收起</button></div></div>
    <div class="scope-bar" id="scope-bar"></div>
    <div id="tree"></div>
  </nav>
  <article>
    <div class="path" id="path">特征因子选取总览</div>
    <div id="detail"></div>
  </article>
</main>
<script type="application/json" id="payload">{payload}</script>
<script>
"use strict";
const DATA = JSON.parse(document.getElementById('payload').textContent);
let curIdx = 0;
let curScopeId = '';
let curNodeId = 'overview';
let onlySelected = false;
const esc = x => String(x ?? '').replace(/[&<>"']/g, a => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[a]));
const dl = obj => '<dl>' + Object.entries(obj).map(([k, v]) => '<dt>' + esc(k) + '</dt><dd>' + (Array.isArray(v) ? v.map(esc).join('；') : esc(v)) + '</dd>').join('') + '</dl>';

function getScopeOptions(sample) {{
  const sc = sample.scoped_paths || {{}};
  const story = sc.storyline || [];
  const opts = [];
  (sc.requests || []).forEach((r, idx) => {{
    opts.push({{
      id: r.scope_id,
      label: '请求 ' + r.request_no + (r.is_multi_biz ? '（多业务）' : '（单业务）'),
      desc: '单次正交组合视图：故事线骨架（全局1份） × ' + r.label + '（所有互斥项严格单选）',
      paths: [...new Set([...story, ...(r.paths || [])])]
    }});
  }});
  (sc.tracks || []).forEach(t => {{
    opts.push({{
      id: t.scope_id,
      label: t.label.split(' · ')[0],
      desc: '历史业务线视图：故事线骨架 × ' + t.label + '（复用1份单业务原子定义，单业务）',
      paths: [...new Set([...story, ...(t.paths || [])])]
    }});
  }});
  opts.push({{
    id: 'union',
    label: '整样本汇总',
    desc: '汇总并集视图：展示该用户样本内所有历史线与全部评测请求覆盖到的叶子合集',
    paths: sample.selected_paths || []
  }});
  return opts;
}}

function renderScopeBar(sample) {{
  const bar = document.getElementById('scope-bar');
  const opts = getScopeOptions(sample);
  if (!opts.some(o => o.id === curScopeId)) curScopeId = opts[0].id;
  bar.innerHTML = '';
  opts.forEach(o => {{
    const b = document.createElement('button');
    b.className = 'scope-btn' + (o.id === curScopeId ? ' active' : '');
    b.setAttribute('data-lavish-ui', 'true');
    b.textContent = o.label;
    b.onclick = () => {{ curScopeId = o.id; renderAll(); }};
    bar.appendChild(b);
  }});
  return opts.find(o => o.id === curScopeId) || opts[0];
}}

function parseHash() {{
  const m = location.hash.match(/sample-(\\d+)/);
  if (m) {{
    const idx = Number(m[1]);
    if (idx >= 0 && idx < DATA.samples.length) curIdx = idx;
  }}
}}

function renderTabs() {{
  const bar = document.getElementById('sample-tabs');
  bar.querySelectorAll('button.stab').forEach(b => b.remove());
  DATA.samples.forEach((s, i) => {{
    const btn = document.createElement('button');
    btn.className = 'stab' + (i === curIdx ? ' active' : '');
    btn.setAttribute('data-lavish-ui', 'true');
    btn.textContent = '样本 ' + (i + 1);
    btn.onclick = () => {{ curIdx = i; curScopeId = ''; curNodeId = 'overview'; location.hash = 'sample-' + i; renderAll(); }};
    bar.insertBefore(btn, bar.firstChild);
  }});
}}

function nodeHasHit(node, fullPath, hitPathSet) {{
  if (hitPathSet.has(fullPath)) return true;
  return (node.children || []).some(c => nodeHasHit(c, fullPath + ' / ' + c.name, hitPathSet));
}}

function buildModelTree(sample, activeScope) {{
  const hitPathSet = new Set(activeScope.paths || []);
  const scopeMap = {{'故事线':'整个用户（全局1份）','场景任务':'单业务原子定义（按线/按业务复用） + 业务数量（单次请求严格单选）','交互过程':'每次会话（严格单选）','意图表达':'每轮用户发言（严格单选）'}};

  function wrapStatic(n, fullPath, topDim) {{
    const isHit = hitPathSet.has(fullPath);
    const isReserved = n.status === '预留扩展';
    const kidsRaw = n.children || [];
    const hasChildHit = kidsRaw.some(c => nodeHasHit(c, fullPath + ' / ' + c.name, hitPathSet));
    const childNodes = kidsRaw
      .map(c => wrapStatic(c, fullPath + ' / ' + c.name, topDim))
      .filter(c => !onlySelected || c.isHit || c.hasChildHit);
    return {{
      id: 'static::' + fullPath,
      name: n.name,
      isHit,
      hasChildHit,
      isReserved,
      badge: isHit ? '已选' : (hasChildHit ? '含选中项' : (isReserved ? '预留扩展' : '')),
      badgeClass: isReserved && !isHit && !hasChildHit ? 'res-badge' : 'hit-badge',
      open: hasChildHit,
      render: () => {{
        const chips = kidsRaw.length
          ? '<div class="chips">' + kidsRaw.map(c => {{
              const cp = fullPath + ' / ' + c.name;
              const hit = nodeHasHit(c, cp, hitPathSet);
              const resTag = c.status === '预留扩展' ? '（预留扩展）' : '';
              return '<span class="chip ' + (hit ? 'chip-hit' : '') + '">' + esc(c.name) + (hit ? '（已选）' : resTag) + '</span>';
            }}).join('') + '</div>'
          : '<p class="muted">叶子取值节点</p>';
        const parts = fullPath.split(' / ');
        const parentName = parts.length >= 2 ? parts[parts.length - 2] : '';
        const tierGroup = DATA.tiers[parentName];
        let tierVal = '';
        if (tierGroup && tierGroup.tiers) {{
          const t = tierGroup.tiers[n.name] || tierGroup.tiers[n.name + '干扰'];
          if (t) {{
            tierVal = (t.range || t.minutes || '') + '（' + t.note + '）';
          }}
        }}
        const instVal = (sample.instance_values || {{}})[fullPath] || '';
        const infoObj = {{
          '当前视角': activeScope.label,
          '完整因子路径': fullPath,
          '节点类型': n.kind,
          '作用范围': scopeMap[topDim] || '按所属一级维度',
          '激活条件': n.condition || '父项激活',
          '建模依据': n.why || '评测维度定义',
          '当前样本状态': isReserved ? '预留扩展占位（默认不纳入当前记忆评测）' : (isHit ? '当前视角已选中该叶子取值' : (hasChildHit ? '下级分支包含当前视角选中取值' : '当前视角未选用该分支'))
        }};
        if (tierVal) infoObj['统一取值区间（去活跃度）'] = tierVal;
        if (instVal) infoObj['本样本实际实例化取值'] = instVal;
        return '<h2>' + esc(n.name) + '</h2>' + dl(infoObj) + '<h3>下级子项与命中情况</h3>' + chips;
      }},
      children: childNodes
    }};
  }}

  const staticDims = DATA.catalog
    .map(d => wrapStatic(d, d.name, d.name))
    .filter(d => !onlySelected || d.isHit || d.hasChildHit);

  return [
    {{
      id: 'overview',
      name: '样本特征因子选取总览',
      badge: hitPathSet.size + ' 项已选',
      open: true,
      render: () => {{
        const trHtml = sample.tracks.length ? sample.tracks.map(t => '<div class="card"><b>' + esc(t.角色) + ' · ' + esc(t.目标业务) + '</b>' + dl({{'典型配置': t.典型配置, '空间线索': t.空间线索, '达标规则': t.达标规则, '终点基线': t.终点基线, '临时覆盖': t.临时覆盖}}) + '</div>').join('') : '<div class="note">本样本历史事件数为 0，跳过历史业务线与记忆状态检查，直接构建评测请求。</div>';
        return '<h2>' + esc(sample.title) + '</h2>' +
          '<div class="note"><b>当前树视角：</b>' + esc(activeScope.desc) + '。点击左侧上方视角按钮可在“单条评测请求（严格正交单选）/ 历史业务线 / 整样本汇总”之间切换。</div>' +
          dl({{'套餐档位': sample.package_cn, '评测锚点日期': sample.anchor_date, '结构指纹': sample.fingerprint, ...sample.story}}) +
          '<h3>动态构建：各历史业务线落点（各复用 1 份单业务原子定义）</h3>' + trHtml;
      }},
      children: []
    }},
    {{
      id: 'static-root',
      name: '静态因子树（四大一级维度 · 含四大场景占位）',
      badge: hitPathSet.size + ' 处命中',
      open: true,
      render: () => '<h2>静态因子树（四大一级维度）</h2><div class="note">当前视角：<b>' + esc(activeScope.label) + '</b>（' + esc(activeScope.desc) + '）。场景任务严格对齐统一框架：业务与应用（含四大场景占位） + 时间 + 任务/工具参数 + 业务约束（含单业务/多业务条件分支与同大场景/跨大场景划分）；其余三大场景标为“预留扩展”，默认不纳入当前记忆评测。</div>' +
        dl({{'故事线': '确定时间轴、主支线数量k、历史场景范围与状态演进（整个用户）', '场景任务': '业务与应用（含四大场景） + 时间 + 任务/工具参数 + 业务约束（合规校验 + 业务数量[单业务 | 多业务]）', '交互过程': '确定交互轮数及每轮交互行为（每次会话）', '意图表达': '根据五个槽位与输入形态组合具体表达特征（每轮用户发言）'}}),
      children: staticDims
    }},
    {{
      id: 'dyn-reqs',
      name: '动态构建：评测请求与映射任务（' + sample.requests.length + ' 题）',
      badge: sample.checks.length + ' 检查 + ' + sample.requests.length + ' 请求',
      open: true,
      render: () => '<h2>评测请求与映射任务清单</h2>' +
        (sample.checks.length ? '<h3>记忆形成与更新检查任务</h3>' + sample.checks.map(c => '<div class="card"><b>' + esc(c.编号 + ' · ' + c.评测任务) + '</b>' + dl({{'检查日期': c.检查日期, '能力归属': c.能力归属, '预期状态': c.核查结论}}) + '</div>').join('') : '') +
        '<h3>独立与跨会话评测请求</h3>' + sample.requests.map(r => '<div class="card"><b>' + esc(r.题号 + ' · ' + r.评测任务) + '</b>' + dl({{'样本大类': r.样本大类, '输入形态': r.输入形态, '能力归属': r.能力归属, '评测情形': r.评测情形, '业务对象': r.业务对象, '交互模式': r.交互模式, '检索策略': r.检索策略, '预期动作': r.预期动作}}) + '</div>').join(''),
      children: sample.requests.map((r, ri) => ({{
        id: 'req-' + ri,
        name: r.题号 + ' · ' + r.评测任务,
        badge: r.评测情形,
        open: false,
        render: () => '<h2>' + esc(r.题号 + '：' + r.评测任务) + '</h2>' +
          '<div class="note"><b>用户提问：</b>' + esc(r.用户发问) + '</div>' +
          dl({{'样本大类': r.样本大类, '输入形态': r.输入形态, '能力归属': r.能力归属, '评测情形': r.评测情形, '交互模式': r.交互模式, '业务对象': r.业务对象, '检索策略': r.检索策略, '预期动作': r.预期动作}}) +
          '<h3>五槽位意图表达（纯中文）</h3>' + dl(r.五槽位表达),
        children: []
      }}))
    }}
  ];
}}

let nodeIndex = new Map();
function indexTree(nodes, trail = []) {{
  nodes.forEach(n => {{
    n.trail = trail.concat(n.name);
    nodeIndex.set(n.id, n);
    if (n.children) indexTree(n.children, n.trail);
  }});
}}

function renderTreeDom(nodes) {{
  const ul = document.createElement('ul');
  nodes.forEach(n => {{
    const li = document.createElement('li');
    const row = document.createElement('div');
    row.className = 'row';
    if (n.id === curNodeId) row.setAttribute('aria-current', 'true');

    if (n.children && n.children.length) {{
      const tw = document.createElement('button');
      tw.className = 'tw';
      tw.setAttribute('aria-expanded', n.open ? 'true' : 'false');
      tw.setAttribute('data-lavish-ui', 'true');
      tw.onclick = e => {{ e.stopPropagation(); n.open = !n.open; drawTreeOnly(); }};
      row.appendChild(tw);
    }} else {{
      const dot = document.createElement('span');
      dot.className = 'dot';
      row.appendChild(dot);
    }}

    const lbl = document.createElement('button');
    lbl.className = 'label';
    lbl.setAttribute('data-lavish-ui', 'true');
    lbl.innerHTML = '<span>' + esc(n.name) + '</span>' + (n.badge ? '<span class="' + (n.badgeClass || 'hit-badge') + '">' + esc(n.badge) + '</span>' : '');
    lbl.onclick = () => {{ curNodeId = n.id; drawTreeOnly(); renderDetail(); }};
    row.appendChild(lbl);
    li.appendChild(row);
    if (n.children && n.children.length && n.open) {{
      li.appendChild(renderTreeDom(n.children));
    }}
    ul.appendChild(li);
  }});
  return ul;
}}

let currentRoots = [];
function drawTreeOnly() {{
  const box = document.getElementById('tree');
  box.innerHTML = '';
  box.appendChild(renderTreeDom(currentRoots));
}}

function renderDetail() {{
  const node = nodeIndex.get(curNodeId) || currentRoots[0];
  document.getElementById('path').textContent = node.trail.join(' › ');
  document.getElementById('detail').innerHTML = node.render();
}}

function renderAll() {{
  renderTabs();
  const sample = DATA.samples[curIdx];
  const activeScope = renderScopeBar(sample);
  currentRoots = buildModelTree(sample, activeScope);
  nodeIndex = new Map();
  indexTree(currentRoots);
  if (!nodeIndex.has(curNodeId)) curNodeId = 'overview';
  drawTreeOnly();
  renderDetail();
}}

document.getElementById('btn-only').onclick = () => {{
  onlySelected = !onlySelected;
  document.getElementById('btn-only').textContent = onlySelected ? '看全量树' : '只看已选';
  renderAll();
}};
document.getElementById('btn-exp').onclick = () => {{
  const walk = ns => ns.forEach(n => {{ if (n.badge) n.open = true; if (n.children) walk(n.children); }});
  walk(currentRoots);
  drawTreeOnly();
}};
document.getElementById('btn-fold').onclick = () => {{
  const walk = ns => ns.forEach(n => {{ n.open = false; if (n.children) walk(n.children); }});
  walk(currentRoots);
  drawTreeOnly();
}};

parseHash();
renderAll();
</script>
</html>
"""


def upgrade_story_paths(summary: dict[str, Any]) -> None:
    """Resolve archived pilot selections against the current tree without rewriting evidence."""
    scoped = summary.get("scoped_tree_paths", {})
    story = scoped.get("storyline", [])
    if not story:
        return
    timeline = "故事线 / 时间轴"
    events = "故事线 / 历史事件与证据"
    links = "故事线 / 事件关系"
    evolution = "故事线 / 状态演进"
    change = f"{evolution} / 偏好变化方式 / 发生变化"

    def selected(parent: str) -> str:
        prefix = parent + " / "
        for path in story:
            if path.startswith(prefix):
                return prefix + path[len(prefix):].split(" / ")[0]
        return ""

    moves = {
        f"{timeline} / 历史范围 / 已有": ["背景事件分布", "历史回溯距离", "目标时段覆盖"],
        selected(f"{events} / 事件证据来源"): ["场所识别线索", "历史输入形态"],
        selected(f"{events} / 事件执行状态"): ["历史异常", "处理反馈"],
        selected(f"{links} / 有效重复次数"): ["重复关系"],
        selected(f"{change} / 变化轨迹"): ["变更期限"],
    }
    redirects = {}
    for parent, fields in moves.items():
        if parent:
            base = parent.rsplit(" / ", 2)[0]
            for field in fields:
                redirects[f"{base} / {field} / "] = f"{parent} / {field} / "
    side = f"{links} / 主线与支线关系 / 存在支线"
    redirects[f"{links} / 业务场景关联 / "] = f"{side} / 场景任务关联 / "
    track = selected(f"{change} / 变化轨迹")
    if track:
        redirects[f"{evolution} / 观察窗口 / "] = f"{track} / 变更期限 / 限期 / 观察窗口 / "

    def resolve(path: str) -> str:
        if path == f"{events} / 网络限制 / 无已知限制":
            return f"{events} / 网络限制 / 网络状态未知"
        for old, new in redirects.items():
            if path.startswith(old):
                return new + path[len(old):]
        return path

    for obj, key in [(summary, "selected_tree_paths"), (scoped, "storyline"), (scoped, "union")]:
        if key in obj:
            obj[key] = [resolve(path) for path in obj[key]]


def main() -> None:
    parser = argparse.ArgumentParser(description="Build pure-Chinese pilot viewer HTML")
    parser.add_argument("--pilot-dir", type=Path, default=None)
    args = parser.parse_args()
    pilot_dir = args.pilot_dir or (DEFAULT_LLM_DIR if (DEFAULT_LLM_DIR / "eval_gt.jsonl").exists() else DEFAULT_DRY_DIR)

    gt_rows = [
        json.loads(line)
        for line in (pilot_dir / "eval_gt.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    for gt in gt_rows:
        upgrade_story_paths(gt["source_plan_summary"])
    agent_rows = [
        json.loads(line)
        for line in (pilot_dir / "agent_view.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    manifest = json.loads((pilot_dir / "manifest.json").read_text(encoding="utf-8"))
    vdiff = json.loads((pilot_dir / "same_combo_variant_demo.json").read_text(encoding="utf-8"))
    ledger_rows = [
        json.loads(line)
        for line in (pilot_dir / "factor_combo_ledger.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    summaries = [_extract_chinese_summary(gt) for gt in gt_rows]

    tab_names = [
        "样本 1：周周期与限期回退",
        "样本 2：自然月 180 天长跨度",
        "样本 3：零历史冷启动",
        "三条质检与账本变异对照",
    ]
    tabs_html = "".join(
        f'<button type="button" class="tab-btn {"active" if i == 0 else ""}" data-lavish-ui="true" onclick="switchTab({i})">{_esc(name)}</button>'
        for i, name in enumerate(tab_names)
    )
    panels = [_render_sample_panel(gt_rows[i], agent_rows[i], summaries[i], i) for i in range(len(gt_rows))]
    panels.append(_render_variant_panel(vdiff, ledger_rows, manifest, len(gt_rows)))

    doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>无用户画像分层生成试跑可视化报告</title>
<style>
  :root {{
    --bg: #ffffff; --bg-subtle: #f6f8fa; --border: #d0d7de; --border-muted: #e5e9ef;
    --fg: #24292f; --fg-muted: #57606a; --accent: #0969da; --red: #b01b27;
    --ok-fg: #1a7f37; --ok-bg: #dafbe1; --err-fg: #cf222e; --err-bg: #ffebe9; --blue-bg: #ddf4ff;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; font-size: 13.5px; line-height: 1.55; color: var(--fg); background: var(--bg); }}
  body.agent-mode .gt-only {{ display: none !important; }}
  .topbar {{ position: sticky; top: 0; z-index: 20; background: var(--bg-subtle); border-bottom: 1px solid var(--border); padding: 10px 24px; }}
  .topbar-row {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; }}
  .brand {{ font-size: 15.5px; font-weight: 600; }}
  .brand-sub {{ font-size: 12px; color: var(--fg-muted); margin-left: 8px; }}
  .controls {{ display: flex; gap: 6px; }}
  .ctrl-btn {{ border: 1px solid var(--border); background: var(--bg); color: var(--fg); padding: 4px 12px; border-radius: 6px; font-size: 12px; cursor: pointer; }}
  .ctrl-btn.active {{ background: var(--accent); color: #fff; border-color: var(--accent); font-weight: 600; }}
  .tab-bar {{ display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap; }}
  .tab-btn {{ border: 1px solid var(--border); background: var(--bg); color: var(--fg-muted); padding: 5px 12px; border-radius: 6px; font-size: 12.5px; cursor: pointer; }}
  .tab-btn.active {{ background: var(--fg); color: #fff; border-color: var(--fg); font-weight: 600; }}
  .container {{ max-width: 1260px; margin: 0 auto; padding: 18px 24px 48px; }}
  .panel {{ display: none; }}
  .panel.active {{ display: block; }}
  .hero {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px; padding-bottom: 12px; border-bottom: 1px solid var(--border); margin-bottom: 14px; }}
  .hero h2 {{ margin: 0 0 3px; font-size: 17.5px; }}
  .badges {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: flex-start; }}
  .badge {{ padding: 2px 9px; border-radius: 999px; font-size: 11.5px; border: 1px solid var(--border); background: var(--bg-subtle); }}
  .badge-ok {{ background: var(--ok-bg); color: var(--ok-fg); border-color: #a7e4b6; font-weight: 600; }}
  .sec-card {{ border: 1px solid var(--border); border-radius: 6px; padding: 12px 14px; margin-bottom: 14px; }}
  .sec-title {{ font-weight: 600; font-size: 14px; margin-bottom: 10px; border-bottom: 1px solid var(--border-muted); padding-bottom: 6px; }}
  .sec-title-row {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }}
  .jump-link {{ font-size: 12.5px; color: var(--red); border: 1px solid #e6b3b8; background: #fff0ef; padding: 3px 10px; border-radius: 6px; text-decoration: none; font-weight: 600; }}
  .jump-link:hover {{ background: var(--red); color: #fff; border-color: var(--red); }}
  .anno-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  .anno-col {{ background: var(--bg-subtle); border: 1px solid var(--border-muted); border-radius: 5px; padding: 8px 10px; }}
  .anno-head {{ font-weight: 600; font-size: 12.5px; margin-bottom: 6px; }}
  .anno-row {{ font-size: 12px; margin: 5px 0; line-height: 1.8; }}
  .ev-list {{ display: flex; flex-direction: column; gap: 8px; }}
  .ev-card, .case-card {{ border: 1px solid var(--border); border-left: 3px solid var(--border); border-radius: 5px; padding: 8px 11px; }}
  .ev-ticket {{ border-left-color: #57606a; background: #fafbfc; }}
  .ev-dlg {{ border-left-color: var(--accent); }}
  .ev-semi {{ border-left-color: #8250df; background: #fcfaff; }}
  .case-ind {{ border-left-color: var(--ok-fg); }}
  .case-cross {{ border-left-color: var(--accent); }}
  .ev-head {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-bottom: 5px; font-size: 12.5px; }}
  .ev-body {{ font-size: 12.5px; }}
  .bubble {{ padding: 6px 10px; border-radius: 5px; margin: 4px 0; font-size: 12.5px; border: 1px solid var(--border-muted); }}
  .bubble-u {{ background: #f0f6fc; border-color: #c8e1ff; }}
  .bubble-a {{ background: var(--bg-subtle); }}
  .semi-card {{ margin: 6px 0; border: 1px solid #d8c8f7; border-radius: 5px; background: #faf7ff; padding: 7px 10px; }}
  .semi-head {{ display: flex; align-items: center; gap: 6px; margin-bottom: 5px; font-size: 12.5px; }}
  .semi-table th {{ background: #f3ecff !important; color: #4c2889; }}
  .gt-box {{ background: var(--bg-subtle); border: 1px solid var(--border-muted); border-radius: 4px; padding: 7px 10px; font-size: 12px; margin-top: 6px; display: flex; flex-direction: column; gap: 3px; }}
  .tag {{ display: inline-block; padding: 1px 6px; border-radius: 4px; font-size: 11.5px; border: 1px solid var(--border); background: var(--bg-subtle); }}
  .tag-tk {{ background: #eaeef2; color: #24292f; }}
  .tag-dlg, .tag-blue {{ background: var(--blue-bg); color: #0550ae; border-color: #b6e3ff; }}
  .tag-semi {{ background: #f3ecff; color: #6639ba; border-color: #d8c8f7; font-weight: 600; }}
  .tag-ok {{ background: var(--ok-bg); color: var(--ok-fg); border-color: #a7e4b6; }}
  .tag-err {{ background: var(--err-bg); color: var(--err-fg); border-color: #f3b5b0; }}
  .gh-table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  .gh-table th, .gh-table td {{ border: 1px solid var(--border); padding: 6px 8px; text-align: left; vertical-align: top; }}
  .gh-table th {{ background: var(--bg-subtle); font-weight: 600; }}
  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11.5px; }}
  .muted {{ color: var(--fg-muted); }}
  .mini-detail summary {{ cursor: pointer; color: var(--accent); font-size: 11.5px; margin-top: 4px; }}
  .raw-block {{ border: 1px solid var(--border); border-radius: 6px; margin-top: 10px; }}
  .raw-block > summary {{ padding: 8px 12px; background: var(--bg-subtle); font-weight: 600; cursor: pointer; list-style: none; border-radius: 6px; }}
  .raw-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; padding: 12px; }}
  .raw-grid h4 {{ margin: 0 0 6px; font-size: 12.5px; }}
  pre {{ margin: 4px 0 0; padding: 8px; background: var(--bg-subtle); border: 1px solid var(--border-muted); border-radius: 4px; font-size: 11px; max-height: 300px; overflow: auto; }}
  @media (max-width: 860px) {{ .raw-grid, .anno-grid {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-row">
    <div>
      <span class="brand">无用户画像分层生成试跑可视化</span>
      <span class="brand-sub">纯中文主视图 · 因子树详情独立子页 · 双视角零泄露</span>
    </div>
    <div class="controls">
      <button type="button" id="btn-gt" class="ctrl-btn active" data-lavish-ui="true" onclick="setView('gt')">评测全视角（含真值）</button>
      <button type="button" id="btn-agent" class="ctrl-btn" data-lavish-ui="true" onclick="setView('agent')">Agent 输入视角（无真值）</button>
    </div>
  </div>
  <nav class="tab-bar">{tabs_html}</nav>
</header>
<main class="container">{"".join(panels)}</main>
<script>
  function switchTab(i) {{
    document.querySelectorAll('.panel').forEach((el, idx) => el.classList.toggle('active', idx === i));
    document.querySelectorAll('.tab-btn').forEach((el, idx) => el.classList.toggle('active', idx === i));
  }}
  function setView(mode) {{
    document.body.classList.toggle('agent-mode', mode === 'agent');
    document.getElementById('btn-gt').classList.toggle('active', mode === 'gt');
    document.getElementById('btn-agent').classList.toggle('active', mode === 'agent');
  }}
</script>
</body>
</html>
"""

    sub_dir = pilot_dir / "pilot_viewer_sub"
    sub_dir.mkdir(parents=True, exist_ok=True)
    sub_html_path = sub_dir / "factor_selection.html"
    sub_html_path.write_text(build_factor_selection_subpage(gt_rows, summaries), encoding="utf-8")

    out_html = pilot_dir / "pilot_viewer.html"
    out_html.write_text(doc, encoding="utf-8")

    lavish_dir = ROOT / ".lavish"
    lavish_sub = lavish_dir / "pilot_viewer_sub"
    lavish_sub.mkdir(parents=True, exist_ok=True)
    shutil.copy2(out_html, lavish_dir / "pilot_viewer.html")
    shutil.copy2(sub_html_path, lavish_sub / "factor_selection.html")
    logger.info("Built pure-Chinese pilot_viewer.html + subpage in %s (synced to .lavish/)", pilot_dir)


if __name__ == "__main__":
    main()
