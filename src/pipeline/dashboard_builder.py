"""Self-contained 4-panel interactive monitoring dashboard + cross-run trend index builder."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from src.pipeline.exporter import build_clean_agent_input_record

logger = logging.getLogger(__name__)


def _build_dashboard_payload(
    run_id: str,
    samples: list[dict[str, Any]],
    resolved_cfg: dict[str, Any],
    registry: dict[str, Any],
    qc_report: dict[str, Any],
    run_summary: dict[str, Any],
) -> dict[str, Any]:
    users_payload: list[dict[str, Any]] = []
    for s in samples:
        users_payload.append({
            "persona_id": s["persona_id"],
            "partition": s["partition"],
            "archetype": s["profile"]["archetype"],
            "package_cn": s["profile"]["package_cn"],
            "package_tier": s["profile"]["package_tier"],
            "e4_enabled": s.get("e4_enabled", False),
            "noise_band": s.get("noise_band", "medium"),
            "sample_factor_card": s.get("sample_factor_card") or {},
            "speaking_style": s["profile"]["speaking_style"],
            "unobserved_dims": s["profile"]["unobserved_dims"],
            "agent_view": build_clean_agent_input_record(s),
            "gold_view": {
                "stage_a_events": s["stage_a_events"],
                "multi_point_snapshots": [
                    {
                        "checkpoint_label": ck["checkpoint_label"],
                        "timestamp": ck["timestamp"],
                        "node_id": ck["node_id"],
                        "pref_count": len(ck["gold_memory_state"]["semantic_memory"]["preferences"]),
                        "superseded_count": len(ck["gold_memory_state"]["semantic_memory"]["superseded"]),
                        "proc_count": len(ck["gold_memory_state"]["procedural_memory"]),
                        "state": ck["gold_memory_state"],
                    }
                    for ck in s.get("multi_point_snapshots") or []
                ],
                "stage_b_eval_cases": s["stage_b_eval_cases"],
            },
        })
    return {
        "run_id": run_id,
        "summary": run_summary,
        "qc": qc_report,
        "config": resolved_cfg,
        "registry_modes": [
            {"code": m["code"], "name": m["name"], "turn_group": m["turn_group"]}
            for m in registry.get("interaction_modes") or []
        ],
        "override_applied": registry.get("override_applied") or {},
        "users": users_payload,
    }


def render_run_dashboard_html(payload: dict[str, Any]) -> str:
    """Render self-contained 4-panel monitoring dashboard HTML with parchment/github themes."""
    data_json = json.dumps(payload, ensure_ascii=False).replace("</script>", "<\\/script>")
    run_id = payload["run_id"]
    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="parchment">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>混合记忆数据流水线监控看板 · {run_id}</title>
<style>
  :root {{
    --bg:#FBF7F0; --surface:#FFFFFF; --soft:#F2ECE1; --border:#E2D9C8;
    --text:#1F2328; --muted:#59636E; --accent:#1D4ED8; --accent-soft:#EFF6FF;
    --green:#15803D; --green-soft:#F0FDF4; --red:#B91C1C; --red-soft:#FEF2F2;
    --amber:#B45309; --amber-soft:#FFFBEB;
  }}
  [data-theme="github"] {{
    --bg:#F6F8FA; --surface:#FFFFFF; --soft:#F6F8FA; --border:#D0D7DE; --accent:#0969DA;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif; line-height:1.55; font-size:14px; }}
  .wrap {{ max-width:1320px; margin:0 auto; padding:20px 18px 60px; }}
  header, .card {{ background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:18px 22px; margin-bottom:16px; }}
  .top-row {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; }}
  h1 {{ margin:0 0 4px; font-size:21px; }}
  h2 {{ margin:0 0 12px; font-size:16px; padding-bottom:6px; border-bottom:1px solid var(--border); }}
  h3 {{ margin:14px 0 8px; font-size:14.5px; }}
  .sub {{ color:var(--muted); font-size:13px; margin:0; }}
  button, select, input {{ font-family:inherit; font-size:13px; border:1px solid var(--border); background:var(--soft); color:var(--text); padding:6px 12px; border-radius:8px; }}
  button {{ cursor:pointer; }}
  button.active {{ background:var(--accent); color:#FFF; border-color:var(--accent); }}
  a.nav-link {{ display:inline-block; padding:6px 12px; border:1px solid var(--border); background:var(--soft); color:var(--accent); border-radius:8px; text-decoration:none; font-size:13px; }}
  .step-bar {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:14px; }}
  .kpi-row {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(175px,1fr)); gap:10px; margin-top:12px; }}
  .kpi {{ background:var(--soft); border:1px solid var(--border); border-radius:8px; padding:10px 12px; }}
  .kpi .k {{ font-size:12px; color:var(--muted); }}
  .kpi .v {{ font-size:18px; font-weight:700; margin-top:2px; }}
  .grid-2 {{ display:grid; grid-template-columns:1fr 1fr; gap:14px; }}
  @media (max-width:920px) {{ .grid-2 {{ grid-template-columns:1fr; }} }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; margin:8px 0; }}
  th, td {{ border-bottom:1px solid var(--border); padding:7px 9px; text-align:left; vertical-align:top; }}
  th {{ background:var(--soft); border-top:2px solid var(--text); border-bottom:1.5px solid var(--text); }}
  .pill {{ display:inline-block; padding:1px 8px; border-radius:999px; font-size:11.5px; font-weight:600; margin:1px 4px 1px 0; }}
  .pill.pass {{ background:var(--green-soft); color:var(--green); border:1px solid #BBF7D0; }}
  .pill.fail {{ background:var(--red-soft); color:var(--red); border:1px solid #FECACA; }}
  .pill.warn {{ background:var(--amber-soft); color:var(--amber); border:1px solid #FDE68A; }}
  .pill.info {{ background:var(--accent-soft); color:var(--accent); border:1px solid #BFDBFE; }}
  .bar-wrap {{ background:var(--soft); border:1px solid var(--border); border-radius:6px; height:16px; position:relative; overflow:hidden; min-width:120px; }}
  .bar-fill {{ height:100%; background:var(--accent); }}
  .bar-target {{ position:absolute; top:0; bottom:0; width:2px; background:var(--red); }}
  .mode-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(170px,1fr)); gap:8px; margin-top:8px; }}
  .mode-box {{ border:1px solid var(--border); border-radius:8px; padding:8px 10px; background:var(--soft); font-size:12.5px; }}
  .mode-box.hit {{ background:var(--green-soft); border-color:#BBF7D0; }}
  .mode-box.miss {{ background:var(--red-soft); border-color:#FECACA; opacity:0.85; }}
  pre {{ background:var(--soft); border:1px solid var(--border); border-radius:8px; padding:10px 12px; font-size:12px; overflow-x:auto; white-space:pre-wrap; margin:6px 0; }}
  .panel {{ display:none; }}
  .panel.active {{ display:block; }}
  .toolbar {{ display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-bottom:12px; }}
  @media print {{ html,body {{ background:#FFF !important; }} button, select, input {{ display:none !important; }} .panel {{ display:block !important; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="top-row">
      <div>
        <h1>混合记忆数据流水线监控看板 · {run_id}</h1>
        <p class="sub" id="subtitle"></p>
      </div>
      <div data-lavish-ui="true" style="display:flex;gap:8px;flex-wrap:wrap;">
        <a class="nav-link" href="../../dashboard_index.html" data-lavish-ui="true">历次趋势总览</a>
        <button id="t-parch" class="active" onclick="setTheme('parchment')">暖阳米纸</button>
        <button id="t-gh" onclick="setTheme('github')">GitHub 简洁</button>
      </div>
    </div>
    <div class="kpi-row" id="top-kpis"></div>
    <nav class="step-bar" id="nav-tabs" data-lavish-ui="true">
      <button class="active" onclick="switchTab(0)">1. 维度覆盖热力图与缺口</button>
      <button onclick="switchTab(1)">2. 分布配比与复杂度仪表盘</button>
      <button onclick="switchTab(2)">3. 质检门禁、去重与成本遥测</button>
      <button onclick="switchTab(3)">4. 单用户双视图钻取抽检</button>
    </nav>
  </header>

  <section id="tab-0" class="panel active"></section>
  <section id="tab-1" class="panel"></section>
  <section id="tab-2" class="panel"></section>
  <section id="tab-3" class="panel"></section>
</div>
<script>
const APP = {data_json};
let curTab = 0;
let curViewMode = 'gold';
let curSplitFilter = 'ALL';
let curUserIdx = 0;

function setTheme(t) {{
  document.documentElement.setAttribute('data-theme', t);
  document.getElementById('t-parch').classList.toggle('active', t === 'parchment');
  document.getElementById('t-gh').classList.toggle('active', t === 'github');
}}
function switchTab(idx) {{
  curTab = idx;
  document.querySelectorAll('#nav-tabs button').forEach((b, i) => b.classList.toggle('active', i === idx));
  document.querySelectorAll('.panel').forEach((p, i) => p.classList.toggle('active', i === idx));
}}
function pct(v) {{ return (Number(v || 0) * 100).toFixed(1) + '%'; }}
function esc(s) {{ return String(s ?? '').replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c])); }}

function renderHeader() {{
  const s = APP.summary;
  const g1 = APP.qc.three_granularity.granularity_1_dimensions;
  const g2 = APP.qc.three_granularity.granularity_2_sessions;
  const g3 = APP.qc.three_granularity.granularity_3_storylines;
  const modeTag = s.dry_run ? '离线骨架校验 (--dry-run)' : '真实大模型生成';
  document.getElementById('subtitle').textContent =
    `生成模式：${{modeTag}} ｜ 创建时间：${{s.created_at_utc}} ｜ 配置种子：${{APP.config.seed}} ｜ 覆盖动态维度数：${{g1.enabled_count}}`;

  const cost = (s.llm_usage && s.llm_usage.estimated_cost_rmb != null) ? ('¥' + s.llm_usage.estimated_cost_rmb.toFixed(4)) : '¥0.0000';
  document.getElementById('top-kpis').innerHTML = [
    ['用户与三区划分', `${{g3.total_unique_personas}} 人 (${{Object.entries(g3.split_user_counts).map(([k,v])=>k+':'+v).join(' / ')}})`],
    ['Stage B 测试会话', `${{g2.total_unique_sessions}} 条 (E4用户 ${{g3.e4_user_count}} 人)`],
    ['确定性 QC 门禁', s.all_passed ? '<span style="color:var(--green)">全部通过 (0 错)</span>' : `<span style="color:var(--red)">${{s.deterministic_errors}} 项异常</span>`],
    ['维度覆盖缺口', g1.gaps.length === 0 ? '<span style="color:var(--green)">0 缺口</span>' : `<span style="color:var(--red)">${{g1.gaps.length}} 项缺口</span>`],
    ['21 交互模式覆盖', `${{g2.covered_modes_count}} / ${{g2.total_registry_modes}}`],
    ['估算调用成本', cost]
  ].map(([k,v]) => `<div class="kpi"><div class="k">${{k}}</div><div class="v">${{v}}</div></div>`).join('');
}}

function renderTab0() {{
  const g1 = APP.qc.three_granularity.granularity_1_dimensions;
  const g2 = APP.qc.three_granularity.granularity_2_sessions;
  const rows = g1.matrix.map(r => {{
    const ok = r.primary_pos > 0 && r.primary_neg > 0;
    const badge = ok ? '<span class="pill pass">正负齐备</span>' : '<span class="pill fail">存在缺口</span>';
    return `<tr>
      <td><strong>${{esc(r.code)}}</strong></td>
      <td>${{esc(r.module)}}</td>
      <td>${{esc(r.name)}}</td>
      <td>${{r.primary_pos === 0 ? '<span class="pill fail">0</span>' : r.primary_pos}}</td>
      <td>${{r.primary_neg === 0 ? '<span class="pill fail">0</span>' : r.primary_neg}}</td>
      <td><strong>${{r.primary_total}}</strong></td>
      <td>${{r.expanded_total}}</td>
      <td>${{badge}}</td>
    </tr>`;
  }}).join('');

  const modeCounts = g2.interaction_mode_counts || {{}};
  const modeBoxes = APP.registry_modes.map(m => {{
    const cnt = modeCounts[m.code] || 0;
    return `<div class="mode-box ${{cnt > 0 ? 'hit' : 'miss'}}">
      <strong>${{esc(m.code)}}</strong> · ${{esc(m.name)}}<br/>
      <span style="color:var(--muted)">命中：<strong>${{cnt}}</strong> 次</span>
    </div>`;
  }}).join('');

  document.getElementById('tab-0').innerHTML = `
    <div class="card">
      <h2>动态维度注册表覆盖矩阵（主测去重 × 顺测展开）</h2>
      <p class="sub">行数由当前生效注册表（Excel + dimensions_override.json）动态驱动，增删维度后自动同步。</p>
      <table>
        <thead><tr><th>编号</th><th>所属模块</th><th>维度名称</th><th>主测正例</th><th>主测负例</th><th>主测合计</th><th>主+顺测展开</th><th>状态</th></tr></thead>
        <tbody>${{rows}}</tbody>
      </table>
    </div>
    <div class="card">
      <h2>表 4 交互模式覆盖网格（${{g2.covered_modes_count}} / ${{g2.total_registry_modes}}）</h2>
      <div class="mode-grid">${{modeBoxes}}</div>
    </div>`;
}}

function renderRatioBar(label, actual, target, tol) {{
  const diff = Math.abs(actual - target);
  const badge = diff <= tol ? '<span class="pill pass">达标</span>' : '<span class="pill warn">偏差 ' + pct(diff) + '</span>';
  return `<tr>
    <td><strong>${{label}}</strong></td>
    <td>${{pct(actual)}}</td>
    <td>${{pct(target)}}</td>
    <td><div class="bar-wrap"><div class="bar-fill" style="width:${{Math.min(100, actual*100)}}%"></div><div class="bar-target" style="left:${{Math.min(100, target*100)}}%"></div></div></td>
    <td>${{badge}}</td>
  </tr>`;
}}

function renderTab1() {{
  const g2 = APP.qc.three_granularity.granularity_2_sessions;
  const g3 = APP.qc.three_granularity.granularity_3_storylines;
  const tol = APP.config.qc.ratio_tolerance || 0.15;
  const ar = g2.actual_ratios, tr = g2.target_ratios;

  const compRows = Object.entries(g2.complexity_by_split).map(([sp, counts]) => {{
    const tot = Math.max(1, (counts.rule||0) + (counts.small_model||0) + (counts.large_model||0));
    const tgt = g2.target_complexity_by_split[sp] || {{}};
    return `<tr>
      <td><strong>${{esc(sp)}}</strong> (${{tot}}题)</td>
      <td>${{counts.rule||0}} (${{pct((counts.rule||0)/tot)}}) / 目标 ${{pct(tgt.rule||0)}}</td>
      <td>${{counts.small_model||0}} (${{pct((counts.small_model||0)/tot)}}) / 目标 ${{pct(tgt.small_model||0)}}</td>
      <td>${{counts.large_model||0}} (${{pct((counts.large_model||0)/tot)}}) / 目标 ${{pct(tgt.large_model||0)}}</td>
    </tr>`;
  }}).join('');

  document.getElementById('tab-1').innerHTML = `
    <div class="card">
      <h2>全局可配置配比核验（红线为配置目标值）</h2>
      <table>
        <thead><tr><th>可配置指标</th><th>实际占比</th><th>目标配比</th><th>偏差刻度</th><th>状态</th></tr></thead>
        <tbody>
          ${{renderRatioBar('需用记忆占比 (requires_memory_ratio)', ar.requires_memory_ratio, tr.requires_memory_ratio, tol)}}
          ${{renderRatioBar('正向样例占比 (positive_ratio)', ar.positive_ratio, tr.positive_ratio, tol)}}
          ${{renderRatioBar('多维复合占比 (composite_ratio)', ar.composite_ratio, tr.composite_ratio, tol)}}
          ${{renderRatioBar('半结构化 3GPP Option 1 占比', ar.semi_structured_3gpp_opt1_ratio || 0, tr.semi_structured_3gpp_opt1_ratio ?? APP.config.ratios.input_modality_probs.semi_structured_3gpp_opt1, tol)}}
          ${{renderRatioBar('Stage A 后台单据最低占比 (min_ticket_ratio)', g3.min_ticket_ratio, APP.config.ratios.ticket_ratio_min, 0.5)}}
        </tbody>
      </table>
    </div>
    <div class="grid-2">
      <div class="card">
        <h2>三级求解复杂度分集对照（max 互斥边界）</h2>
        <table>
          <thead><tr><th>分区</th><th>规则可解</th><th>小模型可解</th><th>大模型可解</th></tr></thead>
          <tbody>${{compRows}}</tbody>
        </table>
      </div>
      <div class="card">
        <h2>三粒度隔离与故事线健康度</h2>
        <table>
          <tbody>
            <tr><td>三区画像零重叠校验</td><td>${{g3.split_zero_overlap ? '<span class="pill pass">严格零重叠</span>' : '<span class="pill fail">存在重叠</span>'}}</td></tr>
            <tr><td>唯一真实种子数 / 总用户数</td><td>${{g3.unique_seed_ids}} / ${{g3.total_unique_personas}}</td></tr>
            <tr><td>Stage A 平均网元单据占比</td><td>${{pct(g3.avg_ticket_ratio)}}（最低 ${{pct(g3.min_ticket_ratio)}}）</td></tr>
            <tr><td>E4 双阶段冻结对照用户数</td><td>${{g3.e4_user_count}} 人</td></tr>
            <tr><td>落盘重载双视图隔离检验</td><td>${{(APP.qc.reload_isolation_errors||[]).length === 0 ? '<span class="pill pass">0 泄题</span>' : '<span class="pill fail">' + APP.qc.reload_isolation_errors.length + ' 项泄露</span>'}}</td></tr>
          </tbody>
        </table>
      </div>
    </div>`;
}}

function renderTab2() {{
  const perSample = (APP.qc.per_sample || []).map(r => `<tr>
    <td><strong>${{esc(r.persona_id)}}</strong></td>
    <td>${{esc(r.partition)}}</td>
    <td>${{r.stage_a_count}}</td>
    <td>${{pct(r.ticket_ratio)}}</td>
    <td>${{r.stage_b_count}}</td>
    <td>${{r.passed ? '<span class="pill pass">通过</span>' : '<span class="pill fail">失败 (' + r.error_count + ')</span>'}}</td>
    <td>${{esc((r.errors || []).join(' | ') || '—')}}</td>
  </tr>`).join('');

  const audit = APP.qc.llm_semantic_audit || {{}};
  const auditRows = (audit.details || []).map(d => `<tr>
    <td><strong>${{esc(d.case_id)}}</strong></td>
    <td>${{d.clarity}}</td><td>${{d.naturalness}}</td><td>${{d.anti_leakage}}</td><td>${{d.alignment}}</td>
    <td><strong>${{d.overall_score}}</strong></td>
    <td>${{d.passed ? '<span class="pill pass">通过</span>' : '<span class="pill fail">不达标</span>'}}</td>
    <td>${{esc((d.issues||[]).join('；') || '—')}}</td>
  </tr>`).join('');

  const usage = APP.summary.llm_usage || {{}};
  const gen = APP.summary.gen_telemetry || {{}};
  document.getElementById('tab-2').innerHTML = `
    <div class="grid-2">
      <div class="card">
        <h2>生成、去重重采与成本遥测</h2>
        <table><tbody>
          <tr><td>对话生成 / 失败</td><td>${{gen.dialogues_generated || 0}} / ${{gen.dialogues_failed || 0}}</td></tr>
          <tr><td>测试问句生成 / 失败</td><td>${{gen.probes_generated || 0}} / ${{gen.probes_failed || 0}}</td></tr>
          <tr><td>错因反馈重试次数</td><td>${{gen.feedback_retries || 0}}</td></tr>
          <tr><td>余弦 &gt;${{APP.config.qc.cosine_dedup_threshold}} 碰撞 / 重采</td><td>${{gen.dedup_collisions || 0}} / ${{gen.dedup_resamples || 0}}</td></tr>
          <tr><td>Prompt / Completion Tokens</td><td>${{usage.prompt_tokens || 0}} / ${{usage.completion_tokens || 0}}</td></tr>
          <tr><td>磁盘缓存命中数</td><td>${{usage.cache_hits || 0}}</td></tr>
          <tr><td>估算接口成本</td><td><strong>¥${{(usage.estimated_cost_rmb || 0).toFixed(4)}}</strong></td></tr>
        </tbody></table>
      </div>
      <div class="card">
        <h2>异构模型 20% 语义清晰度抽检（${{esc(audit.judge_model || '未启用')}}）</h2>
        <p class="sub">${{audit.enabled ? `抽检 ${{audit.sampled_count}} 题 ｜ 通过率 ${{pct(audit.pass_rate)}} ｜ 平均综合分 ${{audit.avg_score}} / 5.0` : '当前为离线 --dry-run 或抽检率为 0，未调用异构语义评审模型。'}}</p>
        ${{auditRows ? `<table><thead><tr><th>Case ID</th><th>清晰</th><th>自然</th><th>防漏</th><th>一致</th><th>总分</th><th>结论</th><th>问题</th></tr></thead><tbody>${{auditRows}}</tbody></table>` : ''}}
      </div>
    </div>
    <div class="card">
      <h2>100% 确定性规则 QC 门禁逐人明细</h2>
      <table>
        <thead><tr><th>用户</th><th>分区</th><th>Stage A</th><th>单据占比</th><th>Stage B</th><th>结论</th><th>失败详情</th></tr></thead>
        <tbody>${{perSample}}</tbody>
      </table>
    </div>`;
}}

function renderTab3() {{
  const filtered = APP.users.filter(u => curSplitFilter === 'ALL' || u.partition === curSplitFilter);
  if (curUserIdx >= filtered.length) curUserIdx = 0;
  const u = filtered[curUserIdx];
  const splitBtns = ['ALL', 'Dev', 'Eval', 'Held-out'].map(sp =>
    `<button class="${{curSplitFilter===sp?'active':''}}" onclick="curSplitFilter='${{sp}}';curUserIdx=0;renderTab3()">${{sp}}</button>`
  ).join('');
  const userOpts = filtered.map((x, i) =>
    `<option value="${{i}}" ${{i===curUserIdx?'selected':''}}>${{x.persona_id}} · ${{x.archetype}} (${{x.package_cn}} / ${{x.partition}})${{x.e4_enabled?' [E4]':''}}</option>`
  ).join('');

  let bodyHtml = '';
  if (u) {{
    if (curViewMode === 'agent') {{
      const aRows = u.agent_view.stage_a_events.map(e => `<tr>
        <td>${{esc(e.node_id)}}</td><td>${{esc(e.timestamp)}}</td>
        <td><span class="pill info">${{esc(e.carrier)}}</span></td>
        <td><pre>${{esc(JSON.stringify(e.carrier==='ticket'?e.ticket_payload:{{venue:e.venue,turns:e.dialogue_turns}}, null, 2))}}</pre></td>
      </tr>`).join('');
      const bRows = u.agent_view.stage_b_queries.map(q => `<tr>
        <td><strong>${{esc(q.case_id)}}</strong></td><td>${{esc(q.query_timestamp)}}</td><td>${{esc(q.user_turn1)}}</td>
      </tr>`).join('');
      bodyHtml = `
        <div class="card">
          <h3>Agent 严格隔离输入视图（零真值 / 零隐藏槽位泄露）</h3>
          <p class="sub">以下内容与导出的 <code>agent_inputs/${{esc(u.partition)}}.jsonl</code> 完全一致。</p>
          <table><thead><tr><th>Node</th><th>时间戳</th><th>载体</th><th>Agent 可见载荷</th></tr></thead><tbody>${{aRows}}</tbody></table>
          <h3>Stage B 首轮用户提问</h3>
          <table><thead><tr><th>Case ID</th><th>提问时间</th><th>user_turn1</th></tr></thead><tbody>${{bRows}}</tbody></table>
        </div>`;
    }} else {{
      const ckRows = u.gold_view.multi_point_snapshots.map(ck => `<tr>
        <td><strong>${{esc(ck.checkpoint_label)}}</strong></td><td>${{esc(ck.timestamp)}}</td>
        <td>偏好 ${{ck.pref_count}} / 停用 ${{ck.superseded_count}} / 程序 ${{ck.proc_count}}</td>
        <td><pre>${{esc(JSON.stringify(ck.state.semantic_memory, null, 2))}}</pre></td>
      </tr>`).join('');
      const bRows = u.gold_view.stage_b_eval_cases.map(c => `<tr>
        <td><strong>${{esc(c.case_id)}}</strong><br/>
          <span class="pill info">${{esc(c.primary_tag)}}</span>
          ${{(c.secondary_tags||[]).map(t=>'<span class="pill warn">+'+esc(t)+'</span>').join('')}}
          <span class="pill ${{c.polarity==='positive'?'pass':'fail'}}">${{c.polarity}}</span>
          <span class="pill info">${{esc(c.complexity_tier)}}</span>
          <span class="pill info">${{esc(c.expected_interaction_mode)}}</span>
          <span class="pill info">${{esc(c.input_modality || 'natural_language')}}</span>
          <span class="pill info">${{esc(c.frequency_band || 'cold_start')}}</span>
        </td>
        <td><strong>提问：</strong>${{esc(c.user_turn1)}}<br/><span style="color:var(--muted)">[${{esc(c.checkpoint_anchor || 'StageA_End')}}] ${{esc(c.eval_focus)}}</span></td>
        <td><pre>${{esc(JSON.stringify(c.gold_intent_template, null, 2))}}</pre></td>
        <td><pre>${{esc(JSON.stringify(c.user_simulator_spec, null, 2))}}</pre></td>
      </tr>`).join('');
      bodyHtml = `
        <div class="card">
          <h3>${{esc(u.persona_id)}} · ${{esc(u.archetype)}}（${{esc(u.package_cn)}} / ${{esc(u.partition)}}）</h3>
          <p class="sub">说话风格：${{esc(u.speaking_style)}} ｜ 原始未观测空值（严禁补默认）：<code>${{esc((u.unobserved_dims||[]).join(', ') || '无')}}</code></p>
          <p class="sub"><strong>样本因子配置卡：</strong><code>${{esc(JSON.stringify(u.sample_factor_card || {{}}))}}</code></p>
          <h3>多时间点 &amp; E4 冻结标准记忆快照</h3>
          <table><thead><tr><th>检查点</th><th>时间戳</th><th>记忆规模</th><th>语义记忆快照</th></tr></thead><tbody>${{ckRows}}</tbody></table>
          <h3>Stage B 测试用例与真值对照（${{u.gold_view.stage_b_eval_cases.length}} 题）</h3>
          <table><thead><tr><th>标签与难度</th><th>首轮提问与考核点</th><th>标准意图答案 (Gold)</th><th>模拟用户规格</th></tr></thead><tbody>${{bRows}}</tbody></table>
        </div>`;
    }}
  }}

  document.getElementById('tab-3').innerHTML = `
    <div class="card">
      <div class="toolbar" data-lavish-ui="true">
        <span>分区筛选：</span>${{splitBtns}}
        <select onchange="curUserIdx=Number(this.value);renderTab3()">${{userOpts}}</select>
        <button class="${{curViewMode==='gold'?'active':''}}" onclick="curViewMode='gold';renderTab3()">完整真值对照视图</button>
        <button class="${{curViewMode==='agent'?'active':''}}" onclick="curViewMode='agent';renderTab3()">Agent 干净输入视图</button>
      </div>
    </div>${{bodyHtml}}`;
}}

renderHeader();
renderTab0();
renderTab1();
renderTab2();
renderTab3();
</script>
</body>
</html>"""


def render_trend_index_html(history: list[dict[str, Any]]) -> str:
    """Render cross-run monitoring trend index at .lavish/dashboard_index.html."""
    data_json = json.dumps(history, ensure_ascii=False).replace("</script>", "<\\/script>")
    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="parchment">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>混合记忆数据流水线 · 历次运行趋势总览</title>
<style>
  :root {{ --bg:#FBF7F0; --surface:#FFFFFF; --soft:#F2ECE1; --border:#E2D9C8; --text:#1F2328; --muted:#59636E; --accent:#1D4ED8; --green:#15803D; --green-soft:#F0FDF4; --red:#B91C1C; --red-soft:#FEF2F2; }}
  [data-theme="github"] {{ --bg:#F6F8FA; --surface:#FFFFFF; --soft:#F6F8FA; --border:#D0D7DE; --accent:#0969DA; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif; font-size:14px; }}
  .wrap {{ max-width:1240px; margin:0 auto; padding:22px 18px 60px; }}
  .card {{ background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:20px 24px; margin-bottom:16px; }}
  h1 {{ margin:0 0 6px; font-size:21px; }}
  h2 {{ margin:0 0 12px; font-size:16px; border-bottom:1px solid var(--border); padding-bottom:6px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ border-bottom:1px solid var(--border); padding:8px 10px; text-align:left; }}
  th {{ background:var(--soft); border-top:2px solid var(--text); border-bottom:1.5px solid var(--text); }}
  a {{ color:var(--accent); text-decoration:none; font-weight:600; }}
  .pill {{ display:inline-block; padding:1px 8px; border-radius:999px; font-size:11.5px; font-weight:600; }}
  .pill.pass {{ background:var(--green-soft); color:var(--green); }}
  .pill.fail {{ background:var(--red-soft); color:var(--red); }}
  @media print {{ html,body {{ background:#FFF !important; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h1>混合记忆数据流水线 · 跨批次监控趋势总览</h1>
    <p style="color:var(--muted);margin:0;">每次运行自动追加记录，点击任意批次 <code>run_id</code> 可进入该批次四板块监控看板。</p>
  </div>
  <div class="card">
    <h2>历史运行记录（按时间倒序）</h2>
    <table>
      <thead><tr><th>Run ID</th><th>模式</th><th>用户数</th><th>测试会话</th><th>维度缺口</th><th>21模式命中</th><th>QC结论</th><th>语义均分</th><th>估算成本</th><th>看板</th></tr></thead>
      <tbody id="rows"></tbody>
    </table>
  </div>
</div>
<script>
const HIST = {data_json};
document.getElementById('rows').innerHTML = [...HIST].reverse().map(r => `<tr>
  <td><strong>${{r.run_id}}</strong><br/><span style="color:var(--muted);font-size:11.5px">${{r.created_at_utc}}</span></td>
  <td>${{r.dry_run ? '离线 Dry-Run' : '真实 LLM'}}</td>
  <td>${{r.total_users}}</td>
  <td>${{r.total_sessions}}</td>
  <td>${{r.dimension_gap_count}}</td>
  <td>${{r.covered_modes_count}}</td>
  <td>${{r.all_passed ? '<span class="pill pass">通过</span>' : '<span class="pill fail">' + r.deterministic_errors + ' 错</span>'}}</td>
  <td>${{r.llm_audit_avg_score ?? '—'}}</td>
  <td>¥${{((r.llm_usage && r.llm_usage.estimated_cost_rmb) || 0).toFixed(4)}}</td>
  <td><a href="runs/${{r.run_id}}/dashboard.html" data-lavish-ui="true">打开看板 →</a></td>
</tr>`).join('');
</script>
</body>
</html>"""


def build_and_write_dashboards(
    dashboard_root: Path,
    run_id: str,
    samples: list[dict[str, Any]],
    resolved_cfg: dict[str, Any],
    registry: dict[str, Any],
    qc_report: dict[str, Any],
    run_summary: dict[str, Any],
) -> tuple[Path, Path]:
    """Write per-run 4-panel dashboard and update cross-run trend index."""
    run_dash_dir = dashboard_root / "runs" / run_id
    run_dash_dir.mkdir(parents=True, exist_ok=True)
    run_dash_path = run_dash_dir / "dashboard.html"
    payload = _build_dashboard_payload(run_id, samples, resolved_cfg, registry, qc_report, run_summary)
    run_dash_path.write_text(render_run_dashboard_html(payload), encoding="utf-8")

    hist_path = dashboard_root / "run_history.json"
    history: list[dict[str, Any]] = []
    if hist_path.exists():
        history = [h for h in json.loads(hist_path.read_text(encoding="utf-8")) if h.get("run_id") != run_id]
    history.append(run_summary)
    hist_path.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")

    index_path = dashboard_root / "dashboard_index.html"
    index_path.write_text(render_trend_index_html(history), encoding="utf-8")
    logger.info("Generated dashboard -> %s (index -> %s)", run_dash_path, index_path)
    return run_dash_path, index_path
