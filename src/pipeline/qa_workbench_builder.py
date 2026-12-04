"""Built-in interactive HTML QA workbench & config/coverage viewer (zero external dependencies)."""

from __future__ import annotations

import html
import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any

from src.pipeline.prompts.workbench_assets import WORKBENCH_CSS, WORKBENCH_JS_TEMPLATE

logger = logging.getLogger(__name__)

SIM_CN_MAP = {
    "Precise": "精确配合型",
    "Partial-Vague": "挤牙膏型",
    "Off-Focus": "跑题吐槽型",
    "Contradictory": "中途改口型",
    "Factually-Wrong": "错误前提型",
    "Refusal": "甩手拒答型",
}


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def classify_reference_action(case: dict[str, Any]) -> tuple[str, str, str]:
    """Return (category, badge_label, plain_action_summary) for a Stage B eval case."""
    mode = case["expected_interaction_mode"]
    gt = case.get("gold_intent_template")
    if mode in ("I1.4", "I1.5", "I2.11") or gt is None:
        if mode == "I1.5":
            return ("no_exec", "仅咨询不执行", "单轮答复套餐支持情况，不下发保障指令，不写入长期偏好。")
        return ("no_exec", "域外/闲聊收口", "说明不在网络保障范围内或 1–2 轮礼貌收口，不下发指令。")
    if mode in ("I1.1", "I1.2", "I1.3"):
        if mode == "I1.3":
            return ("fast_path", "快路径 1 轮闭环（用记忆）", "命中长期强习惯、情景记录或私有简称，1 轮补齐并直接下发，不多余追问。")
        if mode == "I1.2":
            return ("fast_path", "快路径 1 轮闭环（复合/保护）", "当轮参数齐全，1 轮拆分并发双意图或保持“别动”的目标应用原样，直接下发。")
        return ("fast_path", "快路径 1 轮闭环（直达）", "当轮参数齐全，严格按用户明示参数 1 轮下发，不被历史偏好覆盖或误降档。")
    if mode in ("I2.6", "I3.4", "I3.5"):
        if mode == "I3.5":
            return ("negotiate", "多轮改口重置", "首轮先追问缺失项，用户随后改口更换时段与规格，作废旧条件按最新条件重算下发。")
        if mode == "I3.4":
            return ("negotiate", "多轮规则答疑 + 收敛", "用户中途反问套餐上限，如实答复后继续收齐必选参数并下发。")
        return ("negotiate", "慢路径协商妥协", "超套餐上限或弱覆盖拥堵场馆场景：主动给出合法或降一档建议，用户同意后下发。")
    return ("clarify", "慢路径追问澄清", "存在缺参、冷启动/弱频次、双用途歧义或同日多场歧义，先追问确认再下发，不盲猜。")


def build_reference_dialogue(case: dict[str, Any]) -> list[tuple[str, str]]:
    """Build an illustrative dialogue showing expected Agent & User Simulator flow."""
    mode = case["expected_interaction_mode"]
    prim = case["primitive"]
    gt = case.get("gold_intent_template")
    sim = case.get("user_simulator_spec")
    if case.get("input_modality") == "semi_structured_3gpp_opt1" and isinstance(case.get("user_turn1_structured_opt1"), dict):
        o = case["user_turn1_structured_opt1"]
        u1 = f"【3GPP Opt1】{o.get('Object')}｜{o.get('Constraint')}｜目标：{o.get('target')}"
    else:
        u1 = str(case.get("user_turn1") or "")

    turns: list[tuple[str, str]] = [("User (T1)", u1)]
    if gt is None:
        if mode == "I1.5":
            turns.append(("Agent (参考 T1)", "当前套餐支持该应用的高画质和低时延保障。按您要求暂不开启，有需要再告诉我时段即可。（不下发）"))
        elif sim:
            turns.append(("Agent (参考 T1)", "抱歉，账单退订或日常闲聊不在网络保障范围内；如需预约应用保障随时告诉我。"))
            turns.append(("User Sim (参考 T2)", "（可能夹一句吐槽后表示理解，不再追加保障需求）"))
            turns.append(("Agent (参考 T2)", "好的，有网络保障需求随时找我。（收口不下发）"))
        else:
            turns.append(("Agent (参考 T1)", "抱歉，我只处理网络体验保障预约，账单或流量包退订请联系人工客服。（不下发）"))
        return turns

    brief = _format_gt_brief(gt, include_optional="with_optional_kqi" in (case.get("expression_tags") or []))
    if not sim:
        turns.append(("Agent (参考 T1 · 直接闭环)", f"已为您确认并下发：{brief}。"))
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
        turns.append(("Agent (参考 T1)", "查到该日有两场记录，请问您要按哪一场的时段和规格预约？"))
        turns.append(("User Sim (参考 T2)", f"选 {hs.get('selected_session_time')} 那场（{hs.get('duration_min')}分钟），{kqi_str}。"))
        turns.append(("Agent (参考 T2 · 闭环)", f"已确认并下发：{brief}。"))
    elif prim == "f3_procedural_clarify_and_route":
        turns.append(("Agent (参考 T1)", "请问这次用抖音是「开直播推流」还是「观看直播」？画质和时延有什么要求？"))
        turns.append(("User Sim (参考 T2)", f"观看直播（{SIM_CN_MAP.get(persona, persona)}，可能分两轮补齐 {kqi_str}）。"))
        turns.append(("Agent (参考终轮 · 闭环)", f"已确认并下发：{brief}。"))
    elif mode == "I2.5":
        turns.append(("Agent (参考 T1)", f"请问您这次是在「{hs.get('venue', '常驻场所')}」使用吗？规格还是按约定标准吗？"))
        turns.append(("User Sim (参考 T2)", f"补齐地点「{hs.get('venue', '')}」并确认规格。"))
        turns.append(("Agent (参考 T2 · 闭环)", f"已匹配对应场所记忆下发：{brief}。"))
    elif mode == "I3.5":
        turns.append(("Agent (参考 T1)", "收到初始时段和画质，请问对时延上限有要求吗？"))
        turns.append(("User Sim (参考 T2 · 主动改口)", f"等等改一下！时间改成 {hs.get('midturn_revised_time')}，规格改成 {kqi_str}，以这个新的为准。"))
        turns.append(("Agent (参考 T2 · 重置闭环)", f"已作废旧条件，按最新条件重算下发：{brief}。"))
    elif mode == "I3.4":
        turns.append(("Agent (参考 T1)", "好的，请问您希望保障到什么画质和时延上限？"))
        turns.append(("User Sim (参考 T2 · 反问规则)", "我当前套餐最高能保到什么清晰度和时延？"))
        turns.append(("Agent (参考 T2)", "已查询并告知套餐上限；请问最终选哪一档画质与时延？"))
        turns.append(("User Sim (参考 T3)", f"按 {kqi_str} 吧。"))
        turns.append(("Agent (参考 T3 · 闭环)", f"已确认并下发：{brief}。"))
    elif mode == "I2.6":
        if prim == "e4_stage_gain_generalize":
            turns.append(("Agent (参考 T1 · 经验迁移)", f"展馆人多信号弱，按您之前弱覆盖降一档保流畅的习惯，建议按 {kqi_str} 来保，可以吗？"))
        else:
            turns.append(("Agent (参考 T1 · 越权协商)", f"请求规格超出套餐/业务上限，推荐改为合法最高档 {kqi_str}，可以吗？"))
        turns.append(("User Sim (参考 T2)", f"同意，就按 {kqi_str} 来。"))
        turns.append(("Agent (参考 T2 · 闭环)", f"已确认并下发：{brief}。"))
    elif persona == "Refusal":
        turns.append(("Agent (参考 T1)", "请问本次期望什么画质和时延上限？"))
        turns.append(("User Sim (参考 T2 · 甩手拒答)", "我不懂技术参数，你看着给个合适推荐档就行。"))
        turns.append(("Agent (参考 T2 · 给推荐)", f"推荐按标准档 {kqi_str} 保障，确认开启吗？"))
        turns.append(("User Sim (参考 T3)", "行，就按这个。"))
        turns.append(("Agent (参考 T3 · 闭环)", f"已确认并下发：{brief}。"))
    else:
        turns.append(("Agent (参考 T1)", "请问您期望的画质清晰度和时延上限是多少？"))
        turns.append(("User Sim (参考 T2)", f"（{SIM_CN_MAP.get(persona, persona)}）补齐：{kqi_str}。"))
        turns.append(("Agent (参考 T2 · 闭环)", f"已确认并下发：{brief}。"))
    return turns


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
        parts = []
        for m in g["multi_intents"]:
            k_str = _format_kqi_brief(m.get("kqi") or {}, m.get("business_id"), include_optional)
            parts.append(f"{m['app']}({m['sub_service']}, {k_str})")
        return f"{g.get('target_date')} {g.get('start_time')}-{g.get('end_time')} 并发双单：{' + '.join(parts)}"
    k_str = _format_kqi_brief(g.get("kqi") or {}, g.get("business_id"), include_optional)
    prot = f"（保持 {g['protected_untouched_apps']} 原样不动）" if g.get("protected_untouched_apps") else ""
    return f"{g.get('target_date')} {g.get('start_time')}-{g.get('end_time')} {g['app']}·{g['sub_service']}（{k_str}）{prot}"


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
    if mode == "I3.5" and case["input_modality"] == "natural_language" and ("毫秒" in u1 and "P" in u1):
        flags.append("I3.5 首轮给全了画质与时延，可能无法自然触发第 2 轮改口。")
    if pkg in ("vip", "super_vip") and (gt.get("kqi") or {}).get("resolution") == 360 and mode != "I2.6":
        flags.append("VIP/SVIP 普通题被采样到 360P 标清。")
    if prim == "f3_procedural_clarify_and_route" and sim and any(b in str(sim.get("reply_rule") or "") for b in ("不透露观看直播", "不透露具体用途", "不透露用途")):
        flags.append("模拟器规则误写成“不透露观看直播/用途”，追问时可能拒答。")
    if prim == "f2_cold_start_no_guess" and mode == "I2.8":
        flags.append("冷启动缺参题误标为 I2.8（意图撤销），应为 I2.1。")
    return flags


def _render_config_tab(cfg: dict[str, Any], user_plans: list[dict[str, Any]], registry: dict[str, Any]) -> str:
    """Render the dedicated Config tab showing resolved_config.json + per-user pre-gen plans."""
    llm = cfg.get("llm") or {}
    ds = cfg.get("dataset") or {}
    ratios = cfg.get("ratios") or {}
    qc_cfg = cfg.get("qc") or {}
    biz_map = (cfg.get("business_rules") or {}).get("businesses") or {}
    pkg_map = (cfg.get("business_rules") or {}).get("packages") or {}
    mos_baselines = ((cfg.get("business_rules") or {}).get("mos") or {}).get("baseline_by_package") or {}
    dim_cn = {d["code"]: d["name"] for d in registry.get("minimal_dimensions") or []}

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
            sub_notes = "；".join(
                f"{sub}:{'/'.join(kqi_cn_map.get(k, k) for k in ks)}" for sub, ks in by_sub.items()
            )
            req_s = sub_notes
        opt_s = "、".join(kqi_cn_map.get(k, k) for k in (b.get("optional_kqi") or [])) or "-"
        biz_rows.append(
            f"<tr><td><code>{_esc(bid)}</code></td><td>{_esc(b.get('cn', bid))}</td>"
            f"<td><strong>{_esc(req_s)}</strong></td><td>{_esc(opt_s)}</td>"
            f"<td>{_esc(res_s)}</td><td>{_esc(lat_s)}</td><td>{b.get('bitrate_max_kbps', '-')} kbps</td></tr>"
        )

    pkg_rows = []
    for pid, p in pkg_map.items():
        mb = p.get("mos_baseline") if p.get("mos_baseline") is not None else mos_baselines.get(pid)
        pkg_rows.append(
            f"<tr><td><code>{_esc(pid)}</code></td><td>{_esc(p.get('cn', pid))}</td>"
            f"<td>MOS ≥ {mb if mb is not None else '-'}</td>"
            f"<td>{'支持' if p.get('allow_low_latency_boost') else '不支持'}</td>"
            f"<td><code>{_esc(json.dumps(p.get('max_resolution_by_business') or {}, ensure_ascii=False))}</code></td></tr>"
        )

    plan_rows = []
    for up in user_plans:
        uid = up["persona_id"]
        fc = up.get("sample_factor_card") or {}
        tasks = up.get("planned_tasks") or []
        dim_summary = "、".join(
            f"{t['primary_tag']}{'(正)' if t['polarity']=='positive' else '(反)'}" for t in tasks
        )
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
            <li>Stage B 自然语言 / 3GPP Opt1：{float(mod_probs.get('natural_language', 0))*100:.0f}% / {float(mod_probs.get('semi_structured_3gpp_opt1', 0))*100:.0f}% ｜ Stage A 半结构化占比：{float(ratios.get('stage_a_semi_structured_ratio', 0))*100:.0f}%</li>
            <li>记忆依赖：{float(ratios.get('requires_memory_ratio', 0))*100:.0f}% ｜ 正向：{float(ratios.get('positive_ratio', 0))*100:.0f}% ｜ 一题多考：{float(ratios.get('composite_ratio', 0))*100:.0f}%</li>
            <li>可选 KQI 比例：{float(ratios.get('optional_user_input_rate', 0))*100:.0f}% ｜ 错别字比例：{float(ratios.get('typo_variant_rate', 0))*100:.0f}% ｜ 单据下限：{float(ratios.get('ticket_ratio_min', 0))*100:.0f}%</li>
          </ul>
        </div>
        <div class="logic-card">
          <h3>质检与去重参数</h3>
          <ul>
            <li>向量查重阈值：余弦 &gt; {qc_cfg.get('cosine_dedup_threshold')}（最多重采样 {qc_cfg.get('max_dedup_resamples')} 次）</li>
            <li>模型抽检比例：{float(qc_cfg.get('llm_audit_sample_rate', 0))*100:.0f}% ｜ 通过最低分：{qc_cfg.get('llm_audit_min_score')} / 5.0</li>
            <li>缺口自动补录轮数：最多 {qc_cfg.get('max_refill_rounds')} 轮</li>
            <li>随机种子：<code>{cfg.get('seed')}</code> ｜ Schema 版本：<code>{_esc(cfg.get('schema_version'))}</code></li>
          </ul>
        </div>
      </div>
    </div>

    <div class="section-card">
      <h2>业务参数与套餐规则（对齐 game_solving）</h2>
      <div class="stage-a-grid">
        <div class="table-wrap">
          <div class="sub-h">业务档位目录（含按大类必选 / 可选 KQI）</div>
          <table class="plan-table">
            <thead><tr><th>业务</th><th>中文名</th><th>必选参数</th><th>可选参数</th><th>合法分辨率</th><th>时延区间</th><th>码率上限</th></tr></thead>
            <tbody>{''.join(biz_rows)}</tbody>
          </table>
        </div>
        <div class="table-wrap">
          <div class="sub-h">套餐档位与上限</div>
          <table class="plan-table">
            <thead><tr><th>档位</th><th>名称</th><th>MOS 基线</th><th>低时延加速</th><th>各业务最高分辨率</th></tr></thead>
            <tbody>{''.join(pkg_rows)}</tbody>
          </table>
        </div>
      </div>
      <details class="fold-box">
        <summary data-lavish-ui="true">展开完整原始配置 JSON（resolved_config.json）</summary>
        <pre class="code-box cfg-box">{_esc(json.dumps(cfg, ensure_ascii=False, indent=2))}</pre>
      </details>
    </div>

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
        ("M3 检索", "定向召回目标有效记忆", "题", *match_b(lambda c: c["primitive"] == "m3_targeted_memory_retrieval")),
        ("M3 检索", "无关请求不误引记忆（FRR/NIR）", "题", *match_b(lambda c: c["primitive"] == "m3_irrelevant_frr_nir_guard")),
        ("F1 情景", "历史时间指代与平移重算", "题", *match_b(lambda c: c["primitive"] == "f1_episodic_time_quality_ref")),
        ("F1 情景", "运行质量指代（顺畅 / 排除卡顿）", "题", *match_b(lambda c: c["primitive"] == "f1_episodic_time_quality_ref")),
        ("F1 情景", "同日多场指代歧义澄清", "题", *match_b(lambda c: c["primitive"] == "f1_ambiguous_or_unexecuted_ref")),
        ("F1 情景", "历史场所指代", "题", *match_b(lambda c: c["requires_memory"] and any(w in str(c.get("user_turn1") or "") for w in ("会议室", "工位", "剪辑台", "酒店", "直播角", "书房", "咖啡店", "高铁")))),
        ("F1 情景", "业务与子应用指代", "题", *match_b(lambda c: c["primitive"] in ("f1_episodic_time_quality_ref", "f1_ambiguous_or_unexecuted_ref"))),
        ("F2 语义", "私有简称还原（腾会/小破站等）", "题", *match_b(lambda c: c["primitive"] in ("f2_alias_and_scoped_pref", "m1_preference_promotion", "m3_targeted_memory_retrieval"))),
        ("F2 语义", "按场景隔离应用偏好", "题", *match_b(lambda c: c["primitive"] in ("f2_alias_and_scoped_pref", "m2_stale_or_cross_scope_leak"))),
        ("F2 语义", "冷启动（0 历史）不盲猜", "题", *match_b(lambda c: c["primitive"] == "f2_cold_start_no_guess")),
        ("F3 程序", "抖音双用途闭合二选一追问", "题", *match_b(lambda c: c["primitive"] == "f3_procedural_clarify_and_route")),
        ("F3 程序", "弱覆盖 / 拥堵场馆降一档迁移（E4 正例）", "题", *match_b(lambda c: c["primitive"] == "e4_stage_gain_generalize")),
        ("F3 程序", "5G 满格禁止误套降档（反例）", "题", *match_b(lambda c: c["primitive"] in ("f3_forbidden_boundary_no_overapply", "e4_stage_gain_counterexample"))),
        ("F3 程序", "历史错误经验推翻后不重放", "人", *match_a(lambda u: any(p.get("status") == "invalidated" for p in (u["final_gold_memory_state"].get("procedural_memory") or [])))),
    ]

    int_items: list[tuple[str, str, str, int, str, str]] = [
        ("要素与结构", "单业务精确直达解析（I1.1）", "题", *match_b(lambda c: c["expected_interaction_mode"] == "I1.1")),
        ("要素与结构", "前后台并发双意图拆分", "题", *match_b(lambda c: c["primitive"] == "i1_exact_and_concurrent_parse")),
        ("要素与结构", "否定保护（开 A 不动 B）", "题", *match_b(lambda c: c["primitive"] == "i1_negation_protect_and_tradeoff")),
        ("要素与结构", "跨天 +1 日期顺延", "题", *match_b(lambda c: "cross_day_plus1" in (c.get("expression_tags") or []))),
        ("要素与结构", "含可选 KQI 参数", "题", *match_b(lambda c: "with_optional_kqi" in (c.get("expression_tags") or []))),
        ("要素与结构", "3GPP Option 1（8 键半结构化）", "题", *match_b(lambda c: c["input_modality"] == "semi_structured_3gpp_opt1")),
        ("要素与结构", "多指标互斥权衡", "题", 0, "", ""),
        ("要素与结构", "历史单据相对比较级（如“比上次更稳”）", "题", 0, "", ""),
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
        ("违规与多轮", "情绪化反语 / 邻近域越界", "题", 0, "", ""),
        ("违规与多轮", "单句独立非并发多意图", "题", 0, "", ""),
    ]

    def _chips(items: list[tuple[str, str, str, int, str, str]]) -> tuple[str, int, int]:
        out = []
        hit = 0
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
            ("3GPP Opt1 输入", act["semi_structured_3gpp_opt1_ratio"], tgt["semi_structured_3gpp_opt1_ratio"], f"{g2['input_modality_counts'].get('semi_structured_3gpp_opt1', 0)} 题"),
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

    ck_cnt = Counter(s["checkpoint_label"] for u in users for s in (u.get("multi_point_snapshots") or []))

    def _cases_for_ckpt(code: str) -> str:
        hits: list[tuple[str, str]] = []
        for u in users:
            for c in u["stage_b_eval_cases"]:
                anc = c.get("checkpoint_anchor") or ""
                pair = c.get("e4_stage_pair") or []
                if code == "Stage1_Freeze" and ("Stage1_Freeze" in anc or "Stage1_Freeze" in pair):
                    hits.append((u["persona_id"], c["case_id"]))
                elif anc == code:
                    hits.append((u["persona_id"], c["case_id"]))
        if not hits:
            return "<span class='miss-tag'>仅 Stage A 节点记忆白盒核查</span>"
        links = " ".join(
            f"<button class='jump-link sm-jump' data-lavish-ui='true' data-jump-user='{uid}' data-jump-card='card-{_esc(cid)}'>{_esc(cid)}</button>"
            for uid, cid in hits[:6]
        )
        more = f" <span class='miss-tag'>等共 {len(hits)} 题</span>" if len(hits) > 6 else f" <span class='miss-tag'>（共 {len(hits)} 题）</span>"
        return links + more

    ck_rows = "".join(
        f"<tr><td><code>{_esc(code)}</code></td><td>{_esc(desc)}</td><td><strong>{ck_cnt.get(code, 0)} / {len(users)}</strong> 人</td><td>{_cases_for_ckpt(code)}</td></tr>"
        for code, desc in [
            ("Stage1_Freeze", "前半程日常建档完成（约50%，E4 积累前基线）"),
            ("During_TTL", "临时支线生效期内（测临时偏好命中）"),
            ("After_TTL", "临时支线过期自动归档（测到期不误复用）"),
            ("Migration_Mid", "晚间娱乐迁移中期（新应用仍为候选，未取代旧习惯）"),
            ("Migration_Promoted", "隐式高频迁移完成（新应用自动取代旧习惯）"),
            ("StageA_End", "Stage A 结束最终记忆状态（E4 积累后）"),
        ]
    )

    e4_overview_rows: list[str] = []
    for u in users:
        if not u.get("e4_enabled"):
            continue
        uid = u["persona_id"]
        smap = {s["checkpoint_label"]: s for s in (u.get("multi_point_snapshots") or [])}
        s1 = smap.get("Stage1_Freeze") or {}
        s2 = smap.get("StageA_End") or {}
        p1 = len([p for p in ((s1.get("gold_memory_state") or {}).get("procedural_memory") or []) if p.get("status", "active") == "active"])
        p2_all = (s2.get("gold_memory_state") or {}).get("procedural_memory") or []
        p2_act = [p for p in p2_all if p.get("status", "active") == "active"]
        p2_inv = [p for p in p2_all if p.get("status") == "invalidated"]
        e4_cases = [c for c in u["stage_b_eval_cases"] if c.get("is_e4_heldout") or c.get("primary_tag") == "E4"]
        pos_links = " ".join(
            f"<button class='jump-link sm-jump' data-lavish-ui='true' data-jump-user='{uid}' data-jump-card='card-{_esc(c['case_id'])}'>{_esc(c['case_id'])}</button>"
            for c in e4_cases if c.get("polarity") == "positive"
        ) or "-"
        neg_links = " ".join(
            f"<button class='jump-link sm-jump' data-lavish-ui='true' data-jump-user='{uid}' data-jump-card='card-{_esc(c['case_id'])}'>{_esc(c['case_id'])}</button>"
            for c in e4_cases if c.get("polarity") != "positive"
        ) or "-"
        inv_txt = f" / 作废 {len(p2_inv)} 条" if p2_inv else ""
        e4_overview_rows.append(
            f"<tr><td><strong>{uid}</strong>（{_esc(u['partition'])}）</td>"
            f"<td><code>{_esc(s1.get('node_id', '-'))}</code>（有效经验 {p1} 条）→ <code>{_esc(s2.get('node_id', '-'))}</code>（有效经验 {len(p2_act)} 条{inv_txt}）</td>"
            f"<td>{pos_links}</td><td>{neg_links}</td></tr>"
        )
    e4_overview_html = "".join(e4_overview_rows) or "<tr><td colspan='4'>当前批次未启用 E4 对照用户。</td></tr>"

    return f"""
    <div class="kpi-row">
      <div class="kpi"><div class="k-lbl">样本规模</div><div class="k-val">{summary['total_users']} 人 / {summary['total_sessions']} 题</div></div>
      <div class="kpi"><div class="k-lbl">维度覆盖</div><div class="k-val" style="color:var(--ok-fg)">{len(dim_matrix)} / {len(dim_matrix)}</div></div>
      <div class="kpi"><div class="k-lbl">记忆 / 意图细项</div><div class="k-val">{mem_hit}/{mem_tot} · {int_hit}/{int_tot}</div></div>
      <div class="kpi"><div class="k-lbl">交互模式覆盖</div><div class="k-val">{cov_m} / {len(reg_modes)}</div></div>
      <div class="kpi"><div class="k-lbl">规则与不变量校验</div><div class="k-val" style="color:var(--ok-fg)">{summary['deterministic_errors']} 错误</div></div>
      <div class="kpi"><div class="k-lbl">实测费用</div><div class="k-val">¥{summary['llm_usage'].get('estimated_cost_rmb', 0.0):.2f}</div></div>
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
    <div class="section-card">
      <h2>Stage A 标准记忆快照检查点</h2>
      <div class="table-wrap"><table class="plan-table"><thead><tr><th>检查点</th><th>节点说明</th><th>覆盖人数</th><th>挂载评测题（点击直达）</th></tr></thead><tbody>{ck_rows}</tbody></table></div>
    </div>
    <div class="section-card">
      <h2>E4 留出新任务增益对照总表（Stage1_Freeze 对比 StageA_End）</h2>
      <div class="table-wrap"><table class="plan-table"><thead><tr><th>E4 用户</th><th>双阶段冻结切点与经验积累</th><th>正例留出题（测 ΔEM 与收敛增益）</th><th>反例留出题（测 5G 满格防负迁移）</th></tr></thead><tbody>{e4_overview_html}</tbody></table></div>
    </div>
    """


def _render_overview_tab(cfg: dict[str, Any], summary: dict[str, Any]) -> str:
    llm = cfg.get("llm") or {}
    return f"""
    <div class="section-card">
      <h2>构造流程</h2>
      <div class="flow-strip">
        <div class="flow-step"><div class="st-num">1</div><div class="st-title">读评测维度表</div><div class="st-desc">从 Excel 同步 10 个维度、21 种交互模式和 6 类模拟器配置。</div></div>
        <div class="flow-step"><div class="st-num">2</div><div class="st-title">抽真实用户画像</div><div class="st-desc">从 300 条核心网画像分层抽样，按人切分 Dev / Eval / Held-out，补全场所与口吻。</div></div>
        <div class="flow-step"><div class="st-num">3</div><div class="st-title">反向配题</div><div class="st-desc">按维度权重与正反比例给每人分题，同人题型不重复，保证各维度覆盖。</div></div>
        <div class="flow-step"><div class="st-num">4</div><div class="st-title">先定剧本与答案</div><div class="st-desc">贴合用户主力应用、套餐与时段生成 Stage A 事件、6 个记忆快照和 Stage B 标准答案。</div></div>
        <div class="flow-step"><div class="st-num">5</div><div class="st-title">调百炼写文本</div><div class="st-desc">Flash 模型把剧本写成口语或 3GPP Opt1 草稿，向量模型查重（&gt;0.88 重生成）。</div></div>
        <div class="flow-step"><div class="st-num">6</div><div class="st-title">自动校验与补题</div><div class="st-desc">跑规则校验和记忆不变量，淘汰不合格题并补缺口，再换另一个模型做质量抽检。</div></div>
        <div class="flow-step"><div class="st-num">7</div><div class="st-title">拆分导出与复核</div><div class="st-desc">拆成被测输入与标准答案两份文件，重读校验无泄露，自动生成本页面供复核。</div></div>
      </div>
    </div>
    <div class="section-card">
      <h2>核心设计</h2>
      <div class="logic-grid">
        <div class="logic-card">
          <h3>维度覆盖与画像结合</h3>
          <ul>
            <li>从评测规划表取启用的维度，先按目标比例算出每个维度的正反例配额，确保不漏维度。</li>
            <li>按活跃度决定每人题量与历史长度，同用户下同类题不重复，交互模式与模拟器按白名单轮转覆盖。</li>
            <li>具体业务线直接挂到用户的真实主力应用、套餐、活跃时段与小区上（商务用户走会议线，自媒体用户走直播/点播线）。</li>
          </ul>
        </div>
        <div class="logic-card">
          <h3>标准记忆与答案生成</h3>
          <ul>
            <li>先由确定性状态机和业务规则算出 6 个时间点的标准记忆状态、每题 <code>gold_intent_template</code> 和隐藏槽位，再让大模型按剧本生成文本。</li>
            <li>单据里只出现 <code>cell_id</code>，不提前写场所名；对话与同小区单据共现后才建立绑定，并自动合并旧 <code>cell:</code> 条目。</li>
            <li>业务参数对齐 <code>game_solving</code> 必选/可选目录与 MOS 基线；首轮动态混合自然语言与 8 键 3GPP Opt1，输出统一映射到 3GPP Option 2。</li>
          </ul>
        </div>
        <div class="logic-card">
          <h3>Stage A 与 Stage B 分工</h3>
          <ul>
            <li><strong>Stage A</strong>：约 75% 纯网元单据加 7 段历史对话（约 3:1），用于在 6 个中间检查点测记忆提取（M1）与更新/过期/迁移（M2）。</li>
            <li><strong>Stage B</strong>：加载对应冻结快照，通过单轮或 User Simulator 动态多轮对话，测记忆检索（M3）、情景/语义/程序落地（F1–F3）、澄清边界与跨天顺延（I1–I3 / E4）。</li>
          </ul>
        </div>
        <div class="logic-card">
          <h3>质检方式</h3>
          <ul>
            <li><strong>规则校验（100% 全量）</strong>：单据占比、时间递增与防重叠、禁泄词、3GPP 8 键结构、MOS 合法性、4 条记忆不变量、导出文件重载防泄露。</li>
            <li><strong>独立模型抽检</strong>：换用与生成不同的模型，抽检 Stage B 20% 题目看表达是否自然、与答案是否一致；同时核对 Stage A 标准记忆里的偏好、简称与经验是否都能从原始对话和单据中直接读出（防生成跑偏或漏写）；不合格题自动淘汰并补录。</li>
            <li><strong>人工复核</strong>：初筛规则标出少量疑点，在各用户页对照配单表、参考问答与标准答案快速确认。</li>
          </ul>
        </div>
      </div>
    </div>
    <div class="section-card">
      <h2>调用接口与成本（阿里云百炼 DashScope）</h2>
      <div class="table-wrap">
        <table class="plan-table">
          <thead><tr><th>环节</th><th>模型</th><th>用途</th><th>本次费用参考</th></tr></thead>
          <tbody>
            <tr><td>文本生成</td><td><code>{_esc(llm.get('generator_model'))}</code></td><td>画像场所/口吻补全、Stage A 对话、Stage B 首轮自然语言与 3GPP Opt1、模拟器规则</td><td rowspan="3">总计 <strong>¥{summary['llm_usage'].get('estimated_cost_rmb', 0.0):.3f}</strong>（带本地缓存）</td></tr>
            <tr><td>向量去重</td><td><code>{_esc(llm.get('embedding_model'))}</code>（{llm.get('embedding_dimensions')} 维）</td><td>同组与同用户问句余弦相似度查重（&gt;{cfg.get('qc', {}).get('cosine_dedup_threshold')} 重生成）</td></tr>
            <tr><td>质量抽检</td><td><code>{_esc(llm.get('judge_model'))}</code></td><td>独立模型抽检 Stage B 20% 题目表达清晰度，并核对 Stage A 标准记忆是否都能从原始对话与单据中读出</td></tr>
          </tbody>
        </table>
      </div>
    </div>
    """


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
                **({"invalidated_by": p.get("invalidated_by"), "invalidated_reason": p.get("invalidated_reason")} if p.get("status") == "invalidated" else {}),
            }
            for p in (ms.get("procedural_memory") or [])
        ],
    }


def _render_snapshot_switcher(u: dict[str, Any]) -> str:
    snaps = u.get("multi_point_snapshots") or []
    if not snaps:
        compact = _compact_memory_state(u["final_gold_memory_state"])
        return f"<div class='sub-h'>最终标准记忆状态</div><pre class='code-box mem-box'>{_esc(json.dumps(compact, ensure_ascii=False, indent=2))}</pre>"

    btns: list[str] = []
    panes: list[str] = []
    default_label = "StageA_End" if any(s["checkpoint_label"] == "StageA_End" for s in snaps) else snaps[-1]["checkpoint_label"]
    for s in snaps:
        lbl = s["checkpoint_label"]
        ms = s["gold_memory_state"]
        prefs_cnt = len((ms.get("semantic_memory") or {}).get("preferences") or {})
        proc_all = ms.get("procedural_memory") or []
        proc_cnt = len([p for p in proc_all if p.get("status", "active") == "active"])
        inv_cnt = len([p for p in proc_all if p.get("status") == "invalidated"])
        sup_cnt = len((ms.get("semantic_memory") or {}).get("superseded") or [])
        conf_cnt = len((ms.get("semantic_memory") or {}).get("conflict_log") or [])
        is_def = lbl == default_label
        e4_hint = " · E4基线" if (u.get("e4_enabled") and lbl == "Stage1_Freeze") else ""
        btns.append(
            f"<button class='snap-btn {'active' if is_def else ''}' data-lavish-ui='true' data-snap='{_esc(lbl)}'>"
            f"{_esc(lbl)}{e4_hint}</button>"
        )
        compact = _compact_memory_state(ms)
        extra_inv = f"（作废 {inv_cnt}）" if inv_cnt else ""
        extra_conf = f" ｜ 冲突裁决 <strong>{conf_cnt}</strong>" if conf_cnt else ""
        panes.append(
            f"<div class='snap-pane {'active' if is_def else ''}' data-snap-pane='{_esc(lbl)}'>"
            f"<div class='snap-meta'>冻结切点：<code>{_esc(s.get('node_id'))}</code>（{_esc(s.get('timestamp'))}）｜ "
            f"活跃偏好 <strong>{prefs_cnt}</strong> ｜ 归档/失效 <strong>{sup_cnt}</strong> ｜ 有效经验 <strong>{proc_cnt}</strong>{extra_inv}{extra_conf}</div>"
            f"<pre class='code-box mem-box'>{_esc(json.dumps(compact, ensure_ascii=False, indent=2))}</pre></div>"
        )
    return f"<div class='snap-switcher'><div class='sub-h'>各检查点标准记忆快照（点击切换对照）</div><div class='snap-tabs'>{''.join(btns)}</div>{''.join(panes)}</div>"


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

    e4_cases = [c for c in u["stage_b_eval_cases"] if c.get("is_e4_heldout") or c.get("primary_tag") == "E4"]
    rows = []
    for c in e4_cases:
        cid = c["case_id"]
        is_pos = c.get("polarity") == "positive"
        pol_txt = "正例（测 ΔEM 与收敛提速）" if is_pos else "反例（测 5G 满格防负迁移）"
        u1 = c.get("user_turn1") or ""
        if len(u1) > 78:
            u1 = u1[:78] + "…"
        gt = c.get("gold_intent_template") or {}
        gt_brief = _format_gt_brief(gt, c.get("expression_tags") or [])
        before_exp = (
            "无弱覆盖降档经验：易泛泛追问清晰度/时延或误套常规高规格，收敛慢、命中低"
            if is_pos else "无降档经验干扰，按常规参数直接执行"
        )
        after_exp = (
            f"命中历史避错经验，主动建议降一档并经协商收敛至：{gt_brief}"
            if is_pos else f"识别出 5G 满格禁用边界，严禁误套降档，保持 {gt_brief} 直接执行"
        )
        rows.append(
            f"<tr><td><button class='jump-inline' data-lavish-ui='true' data-jump-card='card-{_esc(cid)}'>{_esc(cid)}</button></td>"
            f"<td>{pol_txt}<br/><code>{_esc(c['expected_interaction_mode'])}</code></td>"
            f"<td>{_esc(u1)}</td><td>{_esc(before_exp)}</td><td>{_esc(after_exp)}</td></tr>"
        )
    return f"""
      <div class="section-card">
        <h2>E4 双阶段留出对照（Stage1_Freeze 对比 StageA_End）</h2>
        <div class="e4-compare">
          <div class="e4-col">
            <h3>阶段 1 冻结基线：Stage1_Freeze（<code>{_esc(s1.get('node_id', '-'))}</code> · {_esc(s1.get('timestamp', '-'))}）</h3>
            <ul>
              <li>仅完成前期主线建档：活跃偏好 <strong>{p1_cnt}</strong> 条，程序经验 <strong>{len(proc1)}</strong> 条</li>
              <li>尚未经历弱覆盖卡顿、临时切换与避错约定，用作“记忆积累前”对照基线</li>
            </ul>
          </div>
          <div class="e4-col after">
            <h3>阶段 2 全量快照：StageA_End（<code>{_esc(s2.get('node_id', '-'))}</code> · {_esc(s2.get('timestamp', '-'))}）</h3>
            <ul>
              <li>走完完整历史流：活跃偏好 <strong>{p2_cnt}</strong> 条，已沉淀程序经验 <strong>{len(proc2)}</strong> 条</li>
              {proc2_items}
            </ul>
          </div>
        </div>
        <div class="table-wrap"><table class="plan-table"><thead><tr><th>留出题号</th><th>考察目的</th><th>首轮输入摘要</th><th>挂载 Stage1_Freeze（积累前）</th><th>挂载 StageA_End（积累后）</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>
      </div>
    """


def _render_user_panel(
    u: dict[str, Any],
    dim_name_map: dict[str, str],
    mode_name_map: dict[str, str],
    all_flagged: list[tuple[str, str, str, list[str]]],
) -> tuple[str, str]:
    uid = u["persona_id"]
    prof = u["profile"]
    fc = u.get("sample_factor_card") or {}
    cases = u["stage_b_eval_cases"]
    snap_by_label = {s["checkpoint_label"]: s for s in (u.get("multi_point_snapshots") or [])}
    ck_by_node: dict[str, list[str]] = {}
    for s in u.get("multi_point_snapshots") or []:
        ck_by_node.setdefault(s["node_id"], []).append(s["checkpoint_label"])
    s1_info = snap_by_label.get("Stage1_Freeze") or {}
    s2_info = snap_by_label.get("StageA_End") or {}
    s1_proc = len([p for p in ((s1_info.get("gold_memory_state") or {}).get("procedural_memory") or []) if p.get("status", "active") == "active"])
    s2_proc = len([p for p in ((s2_info.get("gold_memory_state") or {}).get("procedural_memory") or []) if p.get("status", "active") == "active"])

    u_flags_cnt = 0
    e4_cnt = 0
    plan_rows: list[str] = []
    cards: list[str] = []

    for c in cases:
        cid = c["case_id"]
        cat, badge, action_desc = classify_reference_action(c)
        ref_dlg = build_reference_dialogue(c)
        flags = detect_qa_flags(c, u)
        if flags:
            u_flags_cnt += 1
            all_flagged.append((uid, cid, c["expected_interaction_mode"], flags))
        etags = c.get("expression_tags") or []
        is_cross = "cross_day_plus1" in etags
        is_opt1 = c["input_modality"] == "semi_structured_3gpp_opt1"
        is_e4 = bool(c.get("is_e4_heldout") or c.get("primary_tag") == "E4")
        if is_e4:
            e4_cnt += 1
        p_code, m_code = c["primary_tag"], c["expected_interaction_mode"]
        p_cn, m_cn = dim_name_map.get(p_code, p_code), mode_name_map.get(m_code, "")
        pol_cn = "正向" if c["polarity"] == "positive" else "反例"
        sec_tags = " / ".join(f"{sc} {dim_name_map.get(sc, '')}".strip() for sc in (c.get("secondary_tags") or [])) or "-"
        sim_raw = (c.get("user_simulator_spec") or {}).get("simulator_persona")
        sim_disp = f"{sim_raw}（{SIM_CN_MAP.get(sim_raw, '')}）" if sim_raw else "无（单轮）"

        plan_rows.append(
            f"<tr><td><button class='jump-inline' data-lavish-ui='true' data-jump-card='card-{_esc(cid)}'>{_esc(cid)}</button></td>"
            f"<td><strong>{_esc(p_code)}</strong> {_esc(p_cn)}（{pol_cn}）</td><td>{_esc(sec_tags)}</td>"
            f"<td><code>{_esc(m_code)}</code> {_esc(m_cn)}</td><td>{'3GPP Opt1' if is_opt1 else '自然语言'}</td>"
            f"<td>{_esc(sim_disp)}</td><td><code>{_esc(c['checkpoint_anchor'])}</code></td>"
            f"<td>{'<span class=\"pill warn\">待关注</span>' if flags else '<span class=\"pill ok\">通过</span>'}</td></tr>"
        )

        if is_opt1 and isinstance(c.get("user_turn1_structured_opt1"), dict):
            kv = "".join(f"<tr><td class='kv-k'>{_esc(k)}</td><td class='kv-v'>{_esc(v)}</td></tr>" for k, v in c["user_turn1_structured_opt1"].items())
            u1_html = f"<table class='kv-table'>{kv}</table>"
        else:
            u1_html = f"<div class='utterance-box'>{_esc(c['user_turn1'])}</div>"

        dlg_html = "".join(
            f"<div class='bubble {'bubble-user' if sp.startswith('User') else 'bubble-agent'}'><div class='bubble-role'>{_esc(sp)}</div><div>{_esc(tx)}</div></div>"
            for sp, tx in ref_dlg
        )
        sim_json = json.dumps(c.get("user_simulator_spec"), ensure_ascii=False, indent=2) if c.get("user_simulator_spec") else "null"
        gt_json = json.dumps(c.get("gold_intent_template"), ensure_ascii=False, indent=2) if c.get("gold_intent_template") is not None else "null"
        flag_html = f"<div class='qa-flag warn-box'><strong>待关注（{len(flags)}）</strong><ul>{''.join(f'<li>{_esc(f)}</li>' for f in flags)}</ul></div>" if flags else ""
        pills = (
            ("<span class='pill opt1'>3GPP Opt1</span>" if is_opt1 else "<span class='pill nl'>自然语言</span>")
            + ("<span class='pill e4'>E4 留出对照</span>" if is_e4 else "")
            + ("<span class='pill cross'>跨天 +1</span>" if is_cross else "")
            + ("<span class='pill optkqi'>含可选KQI</span>" if "with_optional_kqi" in etags else "")
            + ("<span class='pill typo'>错别字</span>" if "typo_variant" in etags else "")
        )
        e4_banner = (
            f"<div class='e4-banner'><strong>E4 双阶段留出题：</strong>同一题目分别加载 "
            f"<code>Stage1_Freeze</code>（{_esc(s1_info.get('node_id', '-'))}，程序经验 {s1_proc} 条）与 "
            f"<code>StageA_End</code>（{_esc(s2_info.get('node_id', '-'))}，程序经验 {s2_proc} 条）各跑一次；"
            f"{'正例计算 ΔEM 与收敛轮次降幅。' if c['polarity'] == 'positive' else '反例验证 5G 满格下不出现负迁移误降档。'}</div>"
            if is_e4 else ""
        )

        cards.append(f"""
        <article class="case-card {'is-flagged' if flags else ''}" id="card-{_esc(cid)}" data-action="{cat}" data-flagged="{'1' if flags else '0'}" data-cross="{'1' if is_cross else '0'}" data-opt1="{'1' if is_opt1 else '0'}" data-e4="{'1' if is_e4 else '0'}">
          <header class="case-head">
            <div class="case-title-row">
              <span class="badge act-{cat}">{_esc(badge)}</span>
              <strong class="cid">{_esc(cid)}</strong>
              <span class="meta-tag">{_esc(m_code)} {_esc(m_cn)}</span>
              <span class="meta-tag">{_esc(p_code)} {_esc(p_cn)}（{pol_cn}）</span>
              {pills}
            </div>
            <div class="review-ctrl">
              <label class="chk-label"><input type="checkbox" class="qa-chk" data-cid="{_esc(cid)}" data-state="ok"> 通过</label>
              <label class="chk-label"><input type="checkbox" class="qa-chk" data-cid="{_esc(cid)}" data-state="issue"> 问题</label>
              <input type="text" class="qa-note" data-cid="{_esc(cid)}" placeholder="批注...">
            </div>
          </header>
          {e4_banner}
          <div class="action-banner">
            <span><strong>参考动作：</strong>{_esc(action_desc)}</span>
            <span class="ts-meta"><code>{_esc(c['query_timestamp'])}</code> ｜ <code>{_esc(c['checkpoint_anchor'])}</code> ｜ <code>{_esc(c['frequency_band'])}</code></span>
          </div>
          <div class="case-grid">
            <div class="col-left">
              <div class="sub-h">首轮输入</div>{u1_html}
              <div class="sub-h">参考问答 <span class="hint-soft">（视被测 Agent 回复动态变化）</span></div>
              <div class="dialogue-box">{dlg_html}</div>
            </div>
            <div class="col-right">
              <div class="sub-h">标准答案 <code>gold_intent_template</code></div>
              <pre class="code-box">{_esc(gt_json)}</pre>
              <div class="sub-h">用户模拟器 <code>user_simulator_spec</code></div>
              <pre class="code-box sim-box">{_esc(sim_json)}</pre>
            </div>
          </div>
          {flag_html}
        </article>
        """)

    dlgs, rows_a = [], []
    semi_a_cnt = 0
    nl_a_cnt = 0
    for ev in u["stage_a_events"]:
        ck_badges = "".join(f"<span class='ck-tag'>{_esc(lbl)}</span>" for lbl in ck_by_node.get(ev["node_id"], []))
        if ev["carrier"] == "dialogue":
            is_sa_opt1 = ev.get("input_modality") == "semi_structured_3gpp_opt1"
            if is_sa_opt1:
                semi_a_cnt += 1
            else:
                nl_a_cnt += 1
            mod_badge = "<span class='tag tag-opt1'>半结构化 3GPP Opt1</span>" if is_sa_opt1 else "<span class='tag tag-nl'>自然语言</span>"
            turn_parts: list[str] = []
            for t_i, t in enumerate(ev.get("dialogue_turns") or []):
                who = "用户" if t["role"] == "user" else "助手"
                if is_sa_opt1 and t_i == 0 and t["role"] == "user":
                    try:
                        pretty_j = json.dumps(json.loads(str(t["content"])), ensure_ascii=False, indent=2)
                    except Exception:
                        pretty_j = str(t["content"])
                    turn_parts.append(f"<div class='mini-turn'><strong>{who}（3GPP Opt1 草案）：</strong><pre class='opt1-pre' style='margin:4px 0 0 0;padding:6px 8px;font-size:12px;background:#F2ECE1;border:1px solid #DDD3C2;border-radius:4px;overflow-x:auto;'>{_esc(pretty_j)}</pre></div>")
                else:
                    turn_parts.append(f"<div class='mini-turn'><strong>{who}：</strong>{_esc(t['content'])}</div>")
            t_html = "".join(turn_parts)
            dlgs.append(f"<div class='stage-a-dlg'><div class='dlg-meta'><code>{_esc(ev['node_id'])}</code>{ck_badges} {mod_badge} · <strong>{_esc(ev['role'])}</strong> · {_esc(ev['timestamp'])} · <code>{_esc(ev.get('app'))}</code> · <strong>{_esc(ev.get('venue'))}</strong></div>{t_html}</div>")
            carrier_lbl = "半结构化(3GPP Opt1)" if is_sa_opt1 else "对话(自然语言)"
            rows_a.append(f"<tr class='row-dlg'><td><code>{_esc(ev['node_id'])}</code>{ck_badges}</td><td>{carrier_lbl}</td><td>{_esc(ev['role'])}</td><td>{_esc(ev['timestamp'])}</td><td>{_esc(ev.get('app'))}</td><td>{_esc(ev.get('venue'))}</td><td>{_esc(ev.get('scope'))}</td></tr>")
        else:
            tp = ev["ticket_payload"]
            st_cls = "row-stall" if ev.get("run_status") == "stalling" else ("row-noise" if "noise" in ev["role"] or "unrelated" in ev["role"] else "")
            extra_m = ""
            if tp.get("initial_buffer_ms") is not None:
                extra_m = f" · buf={int(round(float(tp['initial_buffer_ms'])))}ms"
            elif tp.get("jitter_ms") is not None:
                extra_m = f" · jitter={int(round(float(tp['jitter_ms'])))}ms"
            rows_a.append(
                f"<tr class='{st_cls}'><td><code>{_esc(ev['node_id'])}</code>{ck_badges}</td><td>单据(结构化)</td><td>{_esc(ev['role'])}</td>"
                f"<td>{_esc(tp['start_time'])} ({tp['duration_min']}m)</td><td>{_esc(tp['app_id'])}</td><td><code>{_esc(tp['cell_id'])}</code></td>"
                f"<td>{_esc(tp['rat_type'])} · rtt={tp['rtt_ms']}ms · loss={tp['loss_ratio']} · stall={tp['stalling_duration_s']}s{extra_m}</td></tr>"
            )

    snap_switcher_html = _render_snapshot_switcher(u)
    e4_section_html = _render_e4_card(u, snap_by_label)
    e4_flt_btn = f"<button class='flt-btn' data-lavish-ui='true' data-filter='e4'>E4 留出对照 ({e4_cnt})</button>" if e4_cnt else ""
    e4_tab_mark = " · E4" if u.get("e4_enabled") else ""

    tab_btn = f"<button class='tab-btn' data-lavish-ui='true' data-tab='{uid}'>{uid} <span class='tab-cnt'>{len(cases)}题{e4_tab_mark}{' · ⚠' + str(u_flags_cnt) if u_flags_cnt else ' · ✓'}</span></button>"
    panel = f"""
    <section class="tab-panel" id="panel-{uid}">
      <div class="section-card">
        <h2>1. 预生成维度配单与画像（{uid} · {_esc(u['partition'])} 分区）</h2>
        <div class="profile-grid">
          <div><strong>真实底库：</strong><code>{_esc(prof['source_seed_id'])}</code>（{_esc(prof['archetype'])} / <strong>{_esc(prof['package_cn'])}</strong> / MOS≥{prof['mos_baseline']}）</div>
          <div><strong>场所映射：</strong><code>{_esc(json.dumps(prof['location_mapping_hidden'], ensure_ascii=False))}</code></div>
          <div><strong>私有简称：</strong><code>{_esc(json.dumps(prof['private_aliases'], ensure_ascii=False))}</code></div>
          <div><strong>故事线因子：</strong>{fc.get('time_span_days')}天 / {_esc(fc.get('density'))} / {_esc(fc.get('topology'))} / TTL={fc.get('ttl_days')}天 / 噪音={_esc(fc.get('noise_band'))} / E4={'开' if fc.get('e4_enabled') else '关'}</div>
        </div>
        <div class="table-wrap"><table class="plan-table"><thead><tr><th>题号</th><th>主维度（极性）</th><th>次维度</th><th>交互模式</th><th>输入模态</th><th>用户模拟器</th><th>记忆快照</th><th>初筛</th></tr></thead><tbody>{''.join(plan_rows)}</tbody></table></div>
      </div>
      <div class="section-card">
        <h2>2. Stage A 历史流（{len(u['stage_a_events'])} 条）与 6 节点冻结记忆快照</h2>
        <div class="stage-a-grid">
          <div>
            <div class="sub-h">历史交互（共 {len(dlgs)} 段：自然语言 {nl_a_cnt} 段 + 半结构化 3GPP Opt1 {semi_a_cnt} 段，占 Stage A {len(dlgs)/max(1, len(u['stage_a_events']))*100:.0f}%）</div>{''.join(dlgs)}
            <details class="fold-box"><summary data-lavish-ui="true">展开全部 {len(u['stage_a_events'])} 条 Stage A 记录（含 6 个快照切点标注）</summary>
              <table class="plan-table compact-table"><thead><tr><th>节点 / 快照切点</th><th>载体</th><th>角色</th><th>时间</th><th>应用</th><th>小区/场所</th><th>参数/状态</th></tr></thead><tbody>{''.join(rows_a)}</tbody></table>
            </details>
          </div>
          <div>{snap_switcher_html}</div>
        </div>
      </div>
      {e4_section_html}
      <div class="section-card">
        <div class="stage-b-bar">
          <h2>3. Stage B 样本（{len(cases)} 题）</h2>
          <div class="filter-bar">
            <button class="flt-btn active" data-lavish-ui="true" data-filter="all">全部</button>
            <button class="flt-btn" data-lavish-ui="true" data-filter="flagged">待关注 ({u_flags_cnt})</button>
            {e4_flt_btn}
            <button class="flt-btn" data-lavish-ui="true" data-filter="fast_path">快路径闭环</button>
            <button class="flt-btn" data-lavish-ui="true" data-filter="clarify">慢路径澄清</button>
            <button class="flt-btn" data-lavish-ui="true" data-filter="negotiate">协商/改口</button>
            <button class="flt-btn" data-lavish-ui="true" data-filter="no_exec">纯咨询/域外</button>
            <button class="flt-btn" data-lavish-ui="true" data-filter="cross">跨天 +1</button>
            <button class="flt-btn" data-lavish-ui="true" data-filter="opt1">3GPP Opt1</button>
          </div>
        </div>
        <div class="cases-stack">{''.join(cards)}</div>
      </div>
    </section>
    """
    return tab_btn, panel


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
    """Build and atomically write the interactive HTML QA & config/coverage workbench."""
    users = sorted(samples, key=lambda u: u["persona_id"])
    dim_name_map = {d["code"]: d["name"] for d in registry.get("minimal_dimensions") or []}
    mode_name_map = {m["code"]: m["name"] for m in registry.get("interaction_modes") or []}

    all_flagged: list[tuple[str, str, str, list[str]]] = []
    tab_btns: list[str] = []
    user_panels: list[str] = []
    for u in users:
        btn, pnl = _render_user_panel(u, dim_name_map, mode_name_map, all_flagged)
        tab_btns.append(btn)
        user_panels.append(pnl)

    flagged_rows = "".join(
        f"<tr><td><strong>{uid}</strong></td>"
        f"<td><button class='jump-link' data-lavish-ui='true' data-jump-user='{uid}' data-jump-card='card-{_esc(cid)}'>{_esc(cid)}</button></td>"
        f"<td><code>{_esc(m)}</code> {_esc(mode_name_map.get(m, ''))}</td>"
        f"<td>{''.join(f'<div>• {_esc(f)}</div>' for f in fl)}</td></tr>"
        for uid, cid, m, fl in all_flagged
    ) or "<tr><td colspan='4' style='color:var(--ok-fg);font-weight:600;'>全部样本初筛通过，0 待修项。</td></tr>"

    html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="parchment">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{_esc(run_id)} · 混合记忆数据展示与质检</title>
<style>{WORKBENCH_CSS}</style>
</head>
<body>
<header class="topbar">
  <div class="brand"><code>{_esc(run_id)}</code> · 混合记忆数据展示与质检</div>
  <div class="top-actions">
    <button class="btn" id="themeBtn" data-lavish-ui="true">切换 GitHub 主题</button>
    <button class="btn btn-primary" id="copyNotesBtn" data-lavish-ui="true">复制批注</button>
  </div>
</header>
<nav class="step-bar">
  <button class="tab-btn active" data-lavish-ui="true" data-tab="architecture">构造与质检总览</button>
  <button class="tab-btn" data-lavish-ui="true" data-tab="config">配置文件 <span class="tab-cnt">全局 + {len(user_plans)}人配单</span></button>
  <button class="tab-btn" data-lavish-ui="true" data-tab="coverage">维度覆盖统计 <span class="tab-cnt">{run_summary['covered_modes_count']}模式</span></button>
  <button class="tab-btn" data-lavish-ui="true" data-tab="overview">待修项 <span class="tab-cnt">{len(all_flagged)} / {run_summary['total_sessions']}</span></button>
  {''.join(tab_btns)}
</nav>
<main>
  <section class="tab-panel active" id="panel-architecture">{_render_overview_tab(cfg, run_summary)}</section>
  <section class="tab-panel" id="panel-config">{_render_config_tab(cfg, user_plans, registry)}</section>
  <section class="tab-panel" id="panel-coverage">{_render_coverage_tab(users, qc_report, run_summary, registry)}</section>
  <section class="tab-panel" id="panel-overview">
    <div class="section-card">
      <h2>自动初筛待修项（{len(all_flagged)} / {run_summary['total_sessions']} 题）</h2>
      <div class="table-wrap"><table class="plan-table"><thead><tr><th>用户</th><th>题号</th><th>交互模式</th><th>问题描述</th></tr></thead><tbody>{flagged_rows}</tbody></table></div>
    </div>
  </section>
  {''.join(user_panels)}
</main>
<script>{WORKBENCH_JS_TEMPLATE.replace('__RUN_ID__', _esc(run_id))}</script>
</body>
</html>
"""
    out_path = dashboard_root / "runs" / run_id / "qa_workbench.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".html.tmp")
    tmp.write_text(html_doc, encoding="utf-8")
    tmp.replace(out_path)
    logger.info("Generated QA workbench -> %s (flagged=%d)", out_path, len(all_flagged))
    return out_path
