"""Stage 6: Consolidated review bundle, interactive HTML overview, and gate accounting.

Generates under ``动态评测样本重构/``:
  - ``门禁验收总表.csv`` (original vs. newly added refactoring gates accounted separately)
  - ``总览与评审验收报告.md`` (Stages 1-6 summary, data handling verdict, replay guide)
  - ``动态评测重构全景看板.html`` (self-contained light-theme interactive overview)
  - ``阶段六产物哈希.json`` (SHA-256 verification for offline replay)
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.dynamic_stage4 import OUT_DIR as STAGE4_DIR, run_stage4
from scripts.run_stage5_experiments import OUT_DIR as STAGE5_DIR, generate_stage5_artifacts

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIR = ROOT / "动态评测样本重构"

GATE_GROUPS: tuple[tuple[str, str, str], ...] = (
    ("新增门禁·阶段二最小闭环", "新增重构门禁", "tests/test_dynamic_pilot.py"),
    ("新增门禁·阶段三画像匹配与绑定", "新增重构门禁", "tests/test_profile_trial.py"),
    ("新增门禁·因子版本迁移与任务差分", "新增重构门禁", "tests/test_factor_transition.py"),
    ("新增门禁·高频习惯与三方一致性", "新增重构门禁", "tests/test_habit_evidence.py"),
    ("新增门禁·证据一致性与联合核对", "新增重构门禁", "tests/test_evidence_consistency.py"),
    ("新增门禁·联合审核规则", "新增重构门禁", "tests/test_joint_review.py"),
    ("新增门禁·阶段四动态会话与状态演进", "新增重构门禁", "tests/test_dynamic_stage4.py"),
    ("新增门禁·阶段五八组实验与五层分账", "新增重构门禁", "tests/test_stage5_experiments.py"),
    ("原有门禁·L1因子定义", "原有基线门禁", "tests/L1_factor_definition/test_factor_definition.py"),
    ("原有门禁·L2因子树结构", "原有基线门禁", "tests/L2_tree_structure/test_tree_structure.py"),
    ("原有门禁·全树证据核查", "原有基线门禁", "tests/test_full_tree_evidence.py"),
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_pytest_group(test_path: str) -> dict[str, Any]:
    cmd = [sys.executable, "-m", "pytest", "-q", test_path]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
    lines = [ln.strip() for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if ln.strip()]
    summary = lines[-1] if lines else ""
    return {
        "测试路径": test_path,
        "通过": proc.returncode == 0,
        "摘要": summary,
    }


def _render_html_dashboard(
    stage4_attr: list[dict[str, Any]],
    stage5_payload: dict[str, Any],
    gate_rows: list[dict[str, Any]],
) -> str:
    ledger = stage5_payload["五层口径任务分账"]
    exps = stage5_payload["八组实验"]
    tagged_n = sum(1 for r in ledger if r["历史已标注数"] > 0)
    struct_n = sum(1 for r in ledger if r["请求结构通过数"] > 0)
    joint_n = sum(1 for r in ledger if r["三方联合候选数"] > 0)
    exec_n = sum(1 for r in ledger if r["动态协议可执行"])
    gate_pass = sum(1 for g in gate_rows if g["状态"] == "通过")

    data_blob = json.dumps(
        {
            "kpis": {
                "tagged": tagged_n,
                "struct": struct_n,
                "joint": joint_n,
                "executable": exec_n,
                "live_executed": 0,
                "gate_pass": gate_pass,
                "gate_total": len(gate_rows),
            },
            "stage4_attr": stage4_attr,
            "exps": exps,
            "ledger": ledger,
            "gates": gate_rows,
        },
        ensure_ascii=False,
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="parchment">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>核心网联接 Agent 动态评测集重构 · 阶段一至六全景验收看板</title>
<style>
:root {{
  --bg: #FBF7F0; --card: #FFFFFF; --sub: #F2ECE1; --border: #E4DAC8;
  --text: #1F2328; --muted: #5C6570; --accent: #1E5A8A; --ok-bg: #E6F4EC;
  --ok-fg: #1A6B40; --warn-bg: #FEF3E2; --warn-fg: #9A5512; --err-bg: #FDECEB; --err-fg: #A12622;
}}
[data-theme="github"] {{
  --bg: #F6F8FA; --card: #FFFFFF; --sub: #F0F3F6; --border: #D0D7DE;
  --text: #1F2328; --muted: #57606A; --accent: #0969DA;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; background: var(--bg); color: var(--text);
  font: 14px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", "Microsoft YaHei", sans-serif;
}}
.wrap {{ max-width: 1180px; margin: 0 auto; padding: 20px 24px 48px; }}
header {{
  display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
  gap: 12px; padding: 16px 20px; background: var(--card); border: 1px solid var(--border);
  border-left: 4px solid var(--accent); border-radius: 10px; margin-bottom: 16px;
}}
h1 {{ margin: 0; font-size: 18px; }}
.sub {{ color: var(--muted); font-size: 12px; margin-top: 4px; }}
.bar {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }}
button {{
  cursor: pointer; border: 1px solid var(--border); background: var(--card); color: var(--text);
  padding: 6px 14px; border-radius: 8px; font-size: 13px; font-weight: 600;
}}
button.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
.kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-bottom: 16px; }}
.kpi {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
.kpi .lbl {{ font-size: 12px; color: var(--muted); }}
.kpi .val {{ font-size: 24px; font-weight: 700; margin: 4px 0; color: var(--accent); }}
.card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; margin-bottom: 16px; }}
.card h2 {{ margin: 0 0 12px; font-size: 15px; border-left: 3px solid var(--accent); padding-left: 8px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
th, td {{ border-bottom: 1px solid var(--border); padding: 8px 10px; text-align: left; vertical-align: top; }}
th {{ background: var(--sub); color: var(--muted); font-weight: 600; }}
.pill {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }}
.ok {{ background: var(--ok-bg); color: var(--ok-fg); }}
.warn {{ background: var(--warn-bg); color: var(--warn-fg); }}
.err {{ background: var(--err-bg); color: var(--err-fg); }}
.muted {{ background: var(--sub); color: var(--muted); }}
.panel {{ display: none; }}
.panel.active {{ display: block; }}
pre {{ background: var(--sub); border: 1px solid var(--border); padding: 10px 12px; border-radius: 8px; font-size: 12px; overflow-x: auto; }}
@media print {{ html, body {{ background: #FFFFFF !important; }} .bar {{ display: none; }} .panel {{ display: block !important; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>核心网联接 Agent 动态评测集重构 · 阶段一至六全景验收看板</h1>
      <div class="sub">体验保障大场景闭环 · 离线确定性复跑（外部模型调用 0 次，费用 0 元）· 严禁以结构通过代替真实智能体通过</div>
    </div>
    <div>
      <button type="button" data-lavish-ui="true" onclick="toggleTheme()">切换浅色主题</button>
    </div>
  </header>

  <div class="kpis" id="kpiGrid"></div>

  <nav class="bar" id="navBar">
    <button type="button" data-lavish-ui="true" class="active" onclick="showTab('overview', this)">六阶段总览与数据结论</button>
    <button type="button" data-lavish-ui="true" onclick="showTab('exps', this)">八组对照实验</button>
    <button type="button" data-lavish-ui="true" onclick="showTab('ledger', this)">65 项任务五层分账</button>
    <button type="button" data-lavish-ui="true" onclick="showTab('stage4', this)">动态会话与状态归因</button>
    <button type="button" data-lavish-ui="true" onclick="showTab('gates', this)">门禁分账总表</button>
  </nav>

  <section id="tab-overview" class="panel active">
    <div class="card">
      <h2>阶段一至六验收状态</h2>
      <table>
        <thead><tr><th>阶段</th><th>核心工作与产出</th><th>状态</th></tr></thead>
        <tbody>
          <tr><td>阶段一 · 冻结基线</td><td>因子作用域表、六维画像映射、65 项任务基线与 326 条历史请求核查</td><td><span class="pill ok">已完成</span></td></tr>
          <tr><td>阶段二 · 最小纵向验证</td><td>10 条独立故事线、12 个输入版本、13 条离线验证轨迹、三形态输入协议</td><td><span class="pill ok">已完成</span></td></tr>
          <tr><td>联合审核 · 三方一致性</td><td>65 项任务路径失配 35→0；326 条请求逐项三方核对（15 项联合候选）</td><td><span class="pill ok">已完成</span></td></tr>
          <tr><td>阶段三 · 分层组合与画像</td><td>300 份画像召回、9 条体验保障故事线、126/126 独立对照、572/572 结构可达</td><td><span class="pill ok">已完成</span></td></tr>
          <tr><td>阶段四 · 动态与状态</td><td>17 条动态故事线（含 8 类边界与故障注入）、三模式执行与标准状态复测归因</td><td><span class="pill ok">已完成</span></td></tr>
          <tr><td>阶段五 · 能力与八组实验</td><td>65 项五层分账 + 5 组固定种子八组对照实验（零外部调用费用）</td><td><span class="pill ok">已完成</span></td></tr>
          <tr><td>阶段六 · 验收与评审整合</td><td>原门禁与新增门禁分账、中文验收报告、交互全景看板与一键复跑脚本</td><td><span class="pill ok">已完成</span></td></tr>
        </tbody>
      </table>
    </div>
    <div class="card">
      <h2>关于存量 4 批数据（batch_04–batch_07）是否需要修改的结论</h2>
      <p><strong>建议：存量 4 批（80 人 / 326 题 / 1,253 条历史事件）冻结归档，暂不原地重洗；评审通过后直接用新架构生成新批次。</strong></p>
      <ul>
        <li><strong>保留价值</strong>：存量 4 批已通过原三道质检，包含 1,579 条带标签历史与评测语料，可继续用于小模型训练提取与历史基线对照。</li>
        <li><strong>已知差距</strong>：存量数据按旧包级规划生成（310 条常规请求中 227 条存在包级规划缺口），缺少结构化输入（0/326）与逐事件动态披露规则；这些差距在后续按新协议生成新批次时一次性补齐即可，避免篡改历史基线。</li>
      </ul>
      <pre>python -m scripts.run_stage6_review</pre>
    </div>
  </section>

  <section id="tab-exps" class="panel">
    <div class="card">
      <h2>八组对照实验实测明细（随机实验 5 组固定种子：11, 23, 37, 53, 71）</h2>
      <div id="expTableWrap"></div>
    </div>
  </section>

  <section id="tab-ledger" class="panel">
    <div class="card">
      <h2>65 项任务五层口径分账（Tagged / Struct / Joint / Executable / Live）</h2>
      <div id="ledgerTableWrap"></div>
    </div>
  </section>

  <section id="tab-stage4" class="panel">
    <div class="card">
      <h2>阶段四 · 17 条体验保障动态故事线连续执行与标准状态复测对照</h2>
      <div id="stage4TableWrap"></div>
    </div>
  </section>

  <section id="tab-gates" class="panel">
    <div class="card">
      <h2>自动化门禁分账总表（原有基线门禁与新增重构门禁分开列账）</h2>
      <div id="gateTableWrap"></div>
    </div>
  </section>
</div>

<script>
const D = {data_blob};
function toggleTheme() {{
  const cur = document.documentElement.getAttribute('data-theme');
  document.documentElement.setAttribute('data-theme', cur === 'parchment' ? 'github' : 'parchment');
}}
function showTab(id, btn) {{
  document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
  document.querySelectorAll('#navBar button').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + id).classList.add('active');
  btn.classList.add('active');
}}
const k = D.kpis;
document.getElementById('kpiGrid').innerHTML = [
  ['历史已标注任务', k.tagged + ' / 65', '存量4批326条请求'],
  ['三方联合候选任务', k.joint + ' / 65', '规划与结构同时齐全'],
  ['动态协议可执行', k.executable + ' / 65', '常规任务池（留出12项单列）'],
  ['真实智能体已执行', k.live_executed + ' / 65', '未接入实机，不填模拟值'],
  ['自动化门禁通过', k.gate_pass + ' / ' + k.gate_total, '原门禁与新门禁分账'],
].map(([l, v, s]) => `<div class="kpi"><div class="lbl">${{l}}</div><div class="val">${{v}}</div><div class="sub">${{s}}</div></div>`).join('');

document.getElementById('expTableWrap').innerHTML = '<table><thead><tr><th>实验</th><th>实测详情（JSON 摘要）</th></tr></thead><tbody>' +
  D.exps.map(e => `<tr><td><strong>${{e.实验名称}}</strong></td><td><pre>${{JSON.stringify(e, null, 2)}}</pre></td></tr>`).join('') + '</tbody></table>';

document.getElementById('ledgerTableWrap').innerHTML = '<table><thead><tr><th>模块</th><th>分支</th><th>任务名称</th><th>极性</th><th>已标注</th><th>结构通过</th><th>联合候选</th><th>协议可执行</th><th>真实执行</th></tr></thead><tbody>' +
  D.ledger.map(r => `<tr><td>${{r.能力模块}}</td><td>${{r.能力分支}}</td><td>${{r.任务名称}}</td><td>${{r.极性}}</td><td>${{r.历史已标注数}}</td><td>${{r.请求结构通过数}}</td><td>${{r.三方联合候选数}}</td><td><span class="pill ${{r.动态协议可执行 ? 'ok' : 'muted'}}">${{r.动态协议可执行 ? '是' : '留出'}}</span></td><td>${{r.真实智能体已执行}}</td></tr>`).join('') + '</tbody></table>';

document.getElementById('stage4TableWrap').innerHTML = '<table><thead><tr><th>编号</th><th>场景名称</th><th>连续模式</th><th>标准复测</th><th>前置偏离</th><th>归因结论</th></tr></thead><tbody>' +
  D.stage4_attr.map(r => `<tr><td><code>${{r.故事线编号}}</code></td><td>${{r.名称}}</td><td><span class="pill ${{r.连续模式通过 ? 'ok' : 'err'}}">${{r.连续模式通过 ? '通过' : '失败'}}</span></td><td><span class="pill ${{r.标准状态复测通过 ? 'ok' : 'err'}}">${{r.标准状态复测通过 ? '通过' : '失败'}}</span></td><td>${{r.前置记忆偏离标准 ? '是' : '否'}}</td><td>${{r.归因结论}}</td></tr>`).join('') + '</tbody></table>';

document.getElementById('gateTableWrap').innerHTML = '<table><thead><tr><th>门禁分组</th><th>归属账本</th><th>测试文件</th><th>状态</th><th>实测摘要</th></tr></thead><tbody>' +
  D.gates.map(g => `<tr><td><strong>${{g.门禁名称}}</strong></td><td>${{g.账本类别}}</td><td><code>${{g.测试路径}}</code></td><td><span class="pill ${{g.状态 === '通过' ? 'ok' : 'err'}}">${{g.状态}}</span></td><td>${{g.摘要}}</td></tr>`).join('') + '</tbody></table>';
</script>
</body>
</html>
"""


def run_stage6_review(
    review_dir: Path = REVIEW_DIR,
    *,
    run_gates: bool = True,
) -> dict[str, Any]:
    review_dir.mkdir(parents=True, exist_ok=True)
    s4 = run_stage4(STAGE4_DIR)
    s5 = generate_stage5_artifacts(STAGE5_DIR)
    s5_payload = json.loads((STAGE5_DIR / "八组实验结果.json").read_text(encoding="utf-8"))

    gate_rows: list[dict[str, Any]] = []
    for name, category, rel_path in GATE_GROUPS:
        if run_gates:
            res = _run_pytest_group(rel_path)
            status = "通过" if res["通过"] else "失败"
            summary = res["摘要"]
        else:
            status = "未执行"
            summary = "跳过门禁执行"
        gate_rows.append(
            {
                "门禁名称": name,
                "账本类别": category,
                "测试路径": rel_path,
                "状态": status,
                "摘要": summary,
            }
        )

    gate_csv = review_dir / "门禁验收总表.csv"
    with gate_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["门禁名称", "账本类别", "测试路径", "状态", "摘要"])
        w.writeheader()
        w.writerows(gate_rows)

    html_path = review_dir / "动态评测重构全景看板.html"
    html_path.write_text(
        _render_html_dashboard(s4["attributions"], s5_payload, gate_rows),
        encoding="utf-8",
    )

    orig_gates = [g for g in gate_rows if g["账本类别"] == "原有基线门禁"]
    new_gates = [g for g in gate_rows if g["账本类别"] == "新增重构门禁"]
    report_lines = [
        "# 核心网联接 Agent 动态评测集重构 · 总览与评审验收报告",
        "",
        "## 一、定位说明（评测集构建阶段）",
        "",
        "- **实际评测执行时的动态控制**：由评测端根据被测智能体的实际回复动态构造下一轮用户输入，同时每条样本均保留标准参考动作、参考轮次、按需披露规则、可接受替代澄清路径与禁用边界。",
        "- **当前交付边界**：已完成体验保障大场景的阶段一至阶段六重构与离线确定性验证，未接入真实被测智能体，不填写模拟模型正确率或端到端时延；另外三大场景按计划暂不展开实例化。",
        "",
        "## 二、存量 4 批数据（batch_04–batch_07）处理建议",
        "",
        "| 问题 | 结论与依据 |",
        "|---|---|",
        "| 是否需要原地修改存量 4 批 | **不需要原地重洗。** 存量 80 人 / 326 题 / 1,253 条历史事件已通过原三道质检，继续冻结作为历史基线与小模型标签训练语料（1,579 条）。 |",
        "| 存量已知缺口如何消化 | 包级规划与实例化脱节（227/310）、缺结构化输入（0/326）、尚有 35 项任务无正式样本，在评审通过后直接用新架构生成新批次时一次性补齐，不篡改旧基线。 |",
        "",
        "## 三、门禁验收分账（原有基线门禁与新增重构门禁分别列账）",
        "",
        f"- **原有基线门禁**：{sum(1 for g in orig_gates if g['状态'] == '通过')} / {len(orig_gates)} 组通过",
        f"- **新增重构门禁**：{sum(1 for g in new_gates if g['状态'] == '通过')} / {len(new_gates)} 组通过",
        "",
        "| 门禁分组 | 账本类别 | 状态 | 实测摘要 |",
        "|---|---|:---:|---|",
    ]
    for g in gate_rows:
        report_lines.append(f"| {g['门禁名称']} | {g['账本类别']} | {g['状态']} | {g['摘要']} |")

    report_lines.extend(
        [
            "",
            "## 四、核心交付清单与一键复跑",
            "",
            "- 阶段一与二：[阶段一与阶段二验收报告.md](阶段一与阶段二验收报告.md)",
            "- 联合审核：[联合审核/三方一致性核对.md](联合审核/三方一致性核对.md)",
            "- 阶段三：[用户画像匹配与合成方案.md](用户画像匹配与合成方案.md)",
            "- 阶段四：[动态与状态/阶段四验收报告.md](动态与状态/阶段四验收报告.md)",
            "- 阶段五：[能力与八组实验/阶段五验收报告.md](能力与八组实验/阶段五验收报告.md)",
            "- 阶段六全景看板：[动态评测重构全景看板.html](动态评测重构全景看板.html) · [门禁验收总表.csv](门禁验收总表.csv)",
            "- 一键全量复跑命令：`python -m scripts.run_stage6_review`",
        ]
    )
    report_md = review_dir / "总览与评审验收报告.md"
    report_md.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    hashes = {
        "门禁验收总表.csv": _sha256(gate_csv),
        "总览与评审验收报告.md": _sha256(report_md),
        "动态评测重构全景看板.html": _sha256(html_path),
        "阶段四产物哈希": s4["hashes"],
        "阶段五产物哈希": s5["hashes"],
    }
    (review_dir / "阶段六产物哈希.json").write_text(
        json.dumps(hashes, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    logger.info("Stage 6 review bundle generated in %s", review_dir)
    return {"gates": gate_rows, "hashes": hashes}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    run_stage6_review()
