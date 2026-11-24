#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行 V2（严格对齐表 1~表 5）首轮 3 样本试点生成、自动化 QC 门禁校验与 HTML 可视化审核报告。"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.v2.llm_renderer import DeepSeekV2Renderer
from src.v2.probe_generator import (
    generate_probes_for_user_001,
    generate_probes_for_user_002,
    generate_probes_for_user_003,
)
from src.v2.qc_gate import validate_sample
from src.v2.storyline_planner import (
    build_pilot_user_001,
    build_pilot_user_002,
    build_pilot_user_003,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

SEED_PATH = ROOT / "data" / "processed" / "seed_profiles.json"
OUT_DATA = ROOT / "data" / "processed" / "v2_pilot_3samples.json"
OUT_QC = ROOT / "data" / "processed" / "v2_pilot_qc_report.json"
OUT_HTML_LAVISH = ROOT / ".lavish" / "v2_pilot_3samples_audit.html"
OUT_HTML_ARTIFACT = Path(r"C:\Users\Administrator\.gemini\antigravity\brain\45c16082-ce2c-4341-805b-57a1728e3f0a\v2_pilot_3samples_audit.html")


def render_audit_html(dataset: dict[str, Any], qc_report: dict[str, Any]) -> str:
    payload = json.dumps({"dataset": dataset, "qc": qc_report}, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="parchment">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>V2 数据集首轮 3 样本试点审核报告（对齐表 1~表 5）</title>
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
  body {{ margin:0; background:var(--bg); color:var(--text); font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif; line-height:1.6; }}
  .wrap {{ max-width:1240px; margin:0 auto; padding:22px 18px 60px; }}
  header, .card {{ background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:20px 24px; margin-bottom:18px; }}
  .top-row {{ display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap; }}
  h1 {{ margin:0 0 6px; font-size:22px; }}
  h2 {{ margin:0 0 12px; font-size:17px; padding-bottom:6px; border-bottom:1px solid var(--border); }}
  h3 {{ margin:14px 0 8px; font-size:15px; }}
  .sub {{ color:var(--muted); font-size:13.5px; margin:0; }}
  button {{ cursor:pointer; border:1px solid var(--border); background:var(--soft); color:var(--text); padding:6px 12px; border-radius:8px; font-size:13px; }}
  button.active {{ background:var(--accent); color:#FFF; border-color:var(--accent); }}
  .tabs {{ display:flex; gap:8px; flex-wrap:wrap; margin-top:14px; }}
  .kpi-row {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:10px; margin-top:14px; }}
  .kpi {{ background:var(--soft); border:1px solid var(--border); border-radius:8px; padding:10px 12px; }}
  .kpi .k {{ font-size:12px; color:var(--muted); }}
  .kpi .v {{ font-size:19px; font-weight:700; margin-top:2px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; margin:8px 0; }}
  th, td {{ border-bottom:1px solid var(--border); padding:8px 10px; text-align:left; vertical-align:top; }}
  th {{ background:var(--soft); border-top:2px solid var(--text); border-bottom:1.5px solid var(--text); }}
  .pill {{ display:inline-block; padding:1px 7px; border-radius:999px; font-size:11.5px; font-weight:600; margin:1px 3px 1px 0; }}
  .pill.ticket {{ background:var(--accent-soft); color:var(--accent); }}
  .pill.dialogue {{ background:var(--green-soft); color:var(--green); }}
  .pill.noise {{ background:var(--amber-soft); color:var(--amber); }}
  .pill.pass {{ background:var(--green-soft); color:var(--green); border:1px solid #BBF7D0; }}
  .pill.fail {{ background:var(--red-soft); color:var(--red); border:1px solid #FECACA; }}
  pre {{ background:var(--soft); border:1px solid var(--border); border-radius:8px; padding:10px 12px; font-size:12px; overflow-x:auto; margin:6px 0; white-space:pre-wrap; }}
  .grid-2 {{ display:grid; grid-template-columns:1fr 1fr; gap:14px; }}
  @media (max-width:900px) {{ .grid-2 {{ grid-template-columns:1fr; }} }}
  @media print {{ html,body {{ background:#FFF !important; }} button {{ display:none !important; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="top-row">
      <div>
        <h1>V2 联接 Agent 数据集首轮 3 样本试点审核报告</h1>
        <p class="sub">严格对齐表 1（故事线与双源隔离）、表 2（要素×表达）、表 3（20 项评测标准）、表 4（21 种交互模式）与表 5（QC 门禁与三区划分）</p>
      </div>
      <div data-lavish-ui="true">
        <button id="t-parch" class="active" onclick="setTheme('parchment')">暖阳米纸</button>
        <button id="t-gh" onclick="setTheme('github')">GitHub 简洁</button>
      </div>
    </div>
    <div class="kpi-row" id="global-kpis"></div>
    <div class="tabs" id="user-tabs" data-lavish-ui="true"></div>
  </header>

  <div id="user-view"></div>
</div>
<script>
const APP = {payload};
let curIdx = 0;

function setTheme(t) {{
  document.documentElement.setAttribute('data-theme', t);
  document.getElementById('t-parch').classList.toggle('active', t === 'parchment');
  document.getElementById('t-gh').classList.toggle('active', t === 'github');
}}

function renderHeader() {{
  const qc = APP.qc;
  const ds = APP.dataset;
  const totalA = ds.samples.reduce((a,s) => a + s.stage_a_events.length, 0);
  const totalB = ds.samples.reduce((a,s) => a + s.stage_b_eval_cases.length, 0);
  document.getElementById('global-kpis').innerHTML = [
    ['试点用户与分区', `${{ds.samples.length}} 用户（Dev / Eval / Held-out）`],
    ['Stage A 历史流事件', `${{totalA}} 条（后台单据占比均 ≥ 70%）`],
    ['Stage B 测试探针', `${{totalB}} 题（含无需记忆与需用记忆）`],
    ['E1.2 自动 QC 门禁', qc.all_passed ? '全部通过 (0 错误)' : `失败 (${{qc.total_errors}} 项)`]
  ].map(([k,v]) => `<div class="kpi"><div class="k">${{k}}</div><div class="v">${{v}}</div></div>`).join('');

  document.getElementById('user-tabs').innerHTML = ds.samples.map((s, i) => `
    <button class="${{i===curIdx?'active':''}}" onclick="selectUser(${{i}})">
      ${{s.persona_id}} · ${{s.profile.archetype}} (${{s.profile.package_tier}} / ${{s.partition}})
    </button>
  `).join('');
}}

function selectUser(i) {{
  curIdx = i;
  renderHeader();
  renderUser();
}}

function renderUser() {{
  const s = APP.dataset.samples[curIdx];
  const q = APP.qc.per_sample[curIdx];
  const fpRows = Object.entries(s.factor_plan).map(([k,v]) => `<tr><td><strong>${{k}}</strong></td><td>${{v ?? '—'}}</td></tr>`).join('');
  const aRows = s.stage_a_events.map(e => {{
    const isNoise = e.role.includes('noise') || e.role.includes('consult') || e.role.includes('chitchat');
    const cPill = `<span class="pill ${{e.carrier}}">${{e.carrier}}</span>` + (isNoise ? '<span class="pill noise">噪声/不入偏好</span>' : '');
    const content = e.carrier === 'ticket'
      ? `app=${{e.app}} (${{e.sub_service}}) | cell=${{e.cell_id}} | dur=${{e.ticket_payload.duration_min}}m | status=${{e.run_status}}${{e.passive_degradation?' [被动降质]':''}}`
      : `场所=${{e.venue}} | ` + e.dialogue_turns.map(t => `${{t.role==='user'?'U':'A'}}: ${{t.content}}`).join(' / ');
    const evTxt = e.memory_events.map(x => x.op).join(', ');
    return `<tr>
      <td><strong>${{e.node_id}}</strong><br/><span style="color:var(--muted);font-size:11.5px">${{e.timestamp}}</span></td>
      <td>${{cPill}}<br/><span style="font-size:11.5px;color:var(--muted)">${{e.role}} · ${{e.coop_mode}}</span></td>
      <td>${{content}}</td>
      <td><span style="font-size:12px">${{evTxt}}</span><br/><span style="font-size:11.5px;color:var(--muted)">语义:${{e.gold_semantic_count}} 失效:${{e.gold_superseded_count}} 程序:${{e.gold_procedural_count}}</span></td>
    </tr>`;
  }}).join('');

  const snapCards = s.multi_point_snapshots.map(sn => `
    <div style="margin-bottom:10px">
      <strong>${{sn.checkpoint_label}}</strong>（${{sn.timestamp}} · ${{sn.node_id}}）
      <pre>${{JSON.stringify({{
        active_preferences: Object.values(sn.gold_memory_state.semantic_memory.preferences).map(p => `${{p.key}} [${{p.status}}, cnt=${{p.count}}, ttl=${{p.ttl_days||'∞'}}]`),
        superseded: sn.gold_memory_state.semantic_memory.superseded.map(p => `${{p.key}} [${{p.status}}, invalid=${{p.t_invalid}}]`),
        expressions: Object.keys(sn.gold_memory_state.semantic_memory.expressions),
        procedural: sn.gold_memory_state.procedural_memory.map(p => p.strategy_id)
      }}, null, 2)}}</pre>
    </div>
  `).join('');

  const bRows = s.stage_b_eval_cases.map(c => `
    <tr>
      <td><strong>${{c.case_id}}</strong><br/><span class="pill ${{c.requires_memory?'dialogue':'ticket'}}">${{c.requires_memory?'需用记忆':'无需记忆基线'}}</span><br/><span style="font-size:11.5px;color:var(--muted)">${{c.expected_interaction_mode}}</span></td>
      <td><strong>首轮输入：</strong>${{c.user_turn1}}<br/><span style="font-size:12px;color:var(--muted)">表2：${{c.table2_tags.join(' / ')}}<br/>表3：${{c.table3_tags.join(' / ')}}</span></td>
      <td><pre>${{JSON.stringify(c.gold_intent_template, null, 2)}}</pre>${{c.user_simulator_spec ? `<pre>模拟器规则: ${{JSON.stringify(c.user_simulator_spec, null, 2)}}</pre>` : ''}}</td>
    </tr>
  `).join('');

  document.getElementById('user-view').innerHTML = `
    <section class="card">
      <h2>1. 人物画像、表 1 故事线因子与 E1.2 自动 QC 门禁</h2>
      <div class="grid-2">
        <div>
          <p><strong>用户：</strong>${{s.persona_id}}（原型：${{s.profile.archetype}} · 套餐：${{s.profile.package_tier}} · 最低 MOS：${{s.profile.mos_baseline.min_mos}} · 分区：${{s.partition}}）</p>
          <p><strong>QC 结果：</strong><span class="pill ${{q.passed?'pass':'fail'}}">${{q.passed?'PASS (0 错误)':'FAIL'}}</span> 单据占比 <strong>${{(q.ticket_ratio*100).toFixed(1)}}%</strong>（Stage A ${{q.stage_a_count}} 条 · Stage B ${{q.stage_b_count}} 题）</p>
          <p><strong>位置物理隔离映射（仅后台可见）：</strong></p>
          <pre>${{JSON.stringify(s.profile.location_mapping_hidden, null, 2)}}</pre>
        </div>
        <div><table><thead><tr><th>表 1 因子</th><th>当前取值</th></tr></thead><tbody>${{fpRows}}</tbody></table></div>
      </div>
    </section>

    <section class="card">
      <h2>2. Stage A：冷启动双源事件流（单据仅含 cell_id · 对话仅含场所名）</h2>
      <table><thead><tr><th style="width:16%">节点与时间</th><th style="width:18%">载体与配合关系</th><th style="width:44%">原始内容（已物理隔离）</th><th style="width:22%">标准记忆状态机转移</th></tr></thead><tbody>${{aRows}}</tbody></table>
    </section>

    <section class="card">
      <h2>3. 多时间点标准记忆快照（支撑 M1/M2 更新滞后与临时回退校验）</h2>
      ${{snapCards}}
    </section>

    <section class="card">
      <h2>4. Stage B：测试探针与用户模拟器规则（对齐表 2 × 表 3 × 表 4）</h2>
      <table><thead><tr><th style="width:20%">用例编号与交互模式</th><th style="width:38%">首轮输入与跨表标签</th><th style="width:42%">标准意图模板与动态模拟器规则</th></tr></thead><tbody>${{bRows}}</tbody></table>
    </section>
  `;
}}

renderHeader();
renderUser();
</script>
</body>
</html>
"""


def main() -> None:
    with open(SEED_PATH, encoding="utf-8") as f:
        seeds = json.load(f)["seeds"]

    u1 = build_pilot_user_001(seeds[1])
    u1["stage_b_eval_cases"] = generate_probes_for_user_001()

    u2 = build_pilot_user_002(seeds[0])
    u2["stage_b_eval_cases"] = generate_probes_for_user_002()

    u3 = build_pilot_user_003(seeds[2])
    u3["stage_b_eval_cases"] = generate_probes_for_user_003()

    samples = [u1, u2, u3]
    llm_meta: dict[str, Any] = {"enabled": False}
    if "--no-llm" not in sys.argv:
        renderer = DeepSeekV2Renderer()
        logger.info("Rendering natural dialogues & probes via %s (%s)...", renderer.cfg["provider"], renderer.cfg["model"])
        samples = [renderer.render_sample(s) for s in samples]
        llm_meta = {"enabled": True, "provider": renderer.cfg["provider"], "model": renderer.cfg["model"], "usage": renderer.usage}
        logger.info("DeepSeek rendering complete: %s", json.dumps(renderer.usage, ensure_ascii=False))

    qc_per_sample = [validate_sample(s) for s in samples]
    qc_report = {
        "schema_version": "2.0",
        "all_passed": all(x["passed"] for x in qc_per_sample),
        "total_errors": sum(x["error_count"] for x in qc_per_sample),
        "llm_render": llm_meta,
        "per_sample": qc_per_sample,
    }
    dataset = {
        "schema_version": "2.0-tables-1-to-5",
        "llm_render": llm_meta,
        "sample_count": len(samples),
        "samples": samples,
    }

    OUT_DATA.parent.mkdir(parents=True, exist_ok=True)
    OUT_DATA.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_QC.write_text(json.dumps(qc_report, ensure_ascii=False, indent=2), encoding="utf-8")

    html = render_audit_html(dataset, qc_report)
    for out_p in (OUT_HTML_LAVISH, OUT_HTML_ARTIFACT):
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(html, encoding="utf-8")

    logger.info("Saved V2 pilot dataset: %s", OUT_DATA)
    logger.info("QC report: %s", json.dumps(qc_report, ensure_ascii=False))
    logger.info("Saved audit HTML: %s", OUT_HTML_LAVISH)


if __name__ == "__main__":
    main()
