"""Incremental coverage & value quantification metrics and drilldown report for rolling datasets.

Computes three batch-over-batch value indicators from the SQLite rolling ledger:
  1. 组合新增率 (combo_novelty_rate): fraction of valid factor combinations in the batch
     not seen in any previous batch.
  2. 评测任务覆盖率 (task_coverage_rate): cumulative distinct evaluation tasks covered
     out of the 65-task registry.
  3. 能力验证条件新增率 (capability_condition_novelty_rate): fraction of
     (task_id, matched_key_factor_conditions) verification pairs in the batch not seen before.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import closing
from pathlib import Path
from typing import Any

from src.pipeline.rolling import _connect
from src.pipeline.rolling_task_planner import TASK_META


_SCENE_CN_MAP: dict[str, str] = {
    "会议": "视频会议",
    "开直播": "视频直播（开播）",
    "看直播": "视频直播（观看）",
    "游戏": "游戏保障",
    "云游戏": "云游戏保障",
    "视频": "视频点播",
    "短视频": "短视频保障",
    "视频通话": "视频通话",
    "语音通话": "语音通话",
    "大文件传输": "大文件传输",
    "网页浏览": "网页浏览",
}


def _find_leaf(paths: list[str], prefix: str) -> str:
    for p in paths:
        if p.startswith(prefix):
            rest = p[len(prefix):].strip(" /")
            if rest:
                return rest.split(" / ")[-1]
    return ""


def _extract_storyline_tag(case: dict[str, Any], factor_paths: list[str]) -> str:
    """Extract concise storyline condition directly from sample factor_paths."""
    if any("历史范围 / 空白" in p for p in factor_paths):
        return "空白历史"
    parts: list[str] = ["已有历史"]
    period = _find_leaf(factor_paths, "故事线 / 事件关系 / 周期粒度 / 固定周期 / ")
    if period:
        parts.append(period)
    elif any("偏好生命周期 / 已形成后演进" in p for p in factor_paths):
        parts.append("偏好演进")
    elif any("偏好生命周期 / 临时" in p for p in factor_paths):
        parts.append("临时调整")
    elif any("偏好生命周期 / 未达门槛" in p for p in factor_paths):
        parts.append("偶发未达门槛")
    elif any("偏好生命周期 / 已形成" in p for p in factor_paths):
        parts.append("稳定偏好")
    if any("干扰" in p and "无干扰" not in p for p in factor_paths if p.startswith("故事线 / ")):
        parts.append("含干扰噪声")
    elif any("主线与支线关系 / 存在支线" in p for p in factor_paths):
        parts.append("含支线")
    return "·".join(parts[:2])


def _extract_scene_tag(case: dict[str, Any], factor_paths: list[str]) -> str:
    """Extract concise scene & task condition from case slots and factor_paths."""
    gt = case.get("expected_gt") or {}
    gold = case.get("gold_intent_template") or gt.get("expected_slots") or {}
    raw_scene = str(gold.get("sub_service") or "")
    if not raw_scene:
        raw_scene = _find_leaf(
            factor_paths, "场景任务 / 业务与应用 / 意图生成体验保障 / 业务类型 / "
        )
    if any(d in p for p in factor_paths for d in ("算网助端", "端网意图节能", "网内意图")):
        scene_lbl = "跨场景意图占位"
    else:
        scene_lbl = _SCENE_CN_MAP.get(raw_scene, raw_scene or "移动网络体验保障")

    biz_cnt = _find_leaf(factor_paths, "场景任务 / 业务约束 / 业务数量 / ")
    anomaly = ""
    _normal_leaves = {
        "合法", "合规", "正常", "均合法", "白名单内且用途匹配",
        "时间合法", "参数合法", "在允许范围内", "未超套餐上限",
    }
    for p in factor_paths:
        if p.startswith("场景任务 / 业务约束 / 合规校验 / "):
            leaf = p.rsplit(" / ", 1)[-1]
            if leaf not in _normal_leaves and "合法" not in leaf and "合规" not in leaf:
                anomaly = leaf
                break
    suffix = anomaly or biz_cnt
    return f"{scene_lbl}·{suffix}" if suffix else scene_lbl


def _extract_interaction_tag(case: dict[str, Any], factor_paths: list[str]) -> str:
    """Extract concise interaction turn length & behavior from case and factor_paths."""
    mode = str(case.get("expected_interaction_mode") or "")
    follow_cnt = len(case.get("follow_up_turns") or [])
    if follow_cnt >= 2 or mode.startswith("I3."):
        turns = "三轮及以上"
    elif follow_cnt == 1 or mode.startswith("I2."):
        turns = "双轮"
    else:
        turns = _find_leaf(factor_paths, "交互过程 / 交互轮数 / 会话长度 / ") or "单轮"

    behavior = ""
    for p in factor_paths:
        if p.startswith("交互过程 / 单轮交互行为 / "):
            segs = p.split(" / ")
            if len(segs) >= 3:
                behavior = segs[2]
                break
    if not behavior:
        behavior = "多轮澄清协商" if turns != "单轮" else "直通办理"
    return f"{turns}·{behavior}"


def _extract_expression_tag(case: dict[str, Any], factor_paths: list[str]) -> str:
    """Extract concise intent expression modality & reference/memory form."""
    mod = (
        "半结构化"
        if case.get("input_modality") == "semi_structured_3gpp_opt1"
        else "自然语言"
    )
    gt = case.get("expected_gt") or {}
    req_cnt = int(gt.get("required_memory_count") or 0)
    cats = list(gt.get("required_recall_categories") or [])
    ref_type = _find_leaf(factor_paths, "意图表达 / 参照方式 / ")
    if not case.get("requires_memory", req_cnt > 0):
        mem_form = "无需记忆"
    elif req_cnt >= 2 and len(cats) >= 2:
        mem_form = "跨类多记忆"
    elif req_cnt >= 2:
        mem_form = f"多条记忆({req_cnt}条)"
    elif ref_type:
        mem_form = f"{ref_type}指代"
    elif any("上下文指代 / 是否引用外部或历史信息 / 是" in p for p in factor_paths):
        mem_form = "引用历史"
    else:
        mem_form = "显式直述"
    return f"{mod}·{mem_form}"


def _translate_capability_row(
    case: dict[str, Any],
    factor_paths: list[str],
    tid: str,
    title: str,
) -> tuple[str, list[dict[str, str]], str]:
    """Build 4-dimension factor combination tags and decoupled evaluation capability description."""
    combo_dims = [
        {"dim": "故事线", "value": _extract_storyline_tag(case, factor_paths)},
        {"dim": "场景任务", "value": _extract_scene_tag(case, factor_paths)},
        {"dim": "交互过程", "value": _extract_interaction_tag(case, factor_paths)},
        {"dim": "意图表达", "value": _extract_expression_tag(case, factor_paths)},
    ]
    combo_readable = " ＋ ".join(f"{d['dim']}：{d['value']}" for d in combo_dims)

    gt = case.get("expected_gt") or {}
    rule = str(gt.get("check_rule") or "").strip().rstrip("。")
    clean_title = (
        title.replace("F3程序经验", "程序经验")
        .replace("程序经验正例：", "")
        .replace("程序经验反例：", "")
        .replace("（正例）", "")
        .replace("（反例）", "")
        .strip()
    )
    capability_desc = (
        rule.replace("F3程序经验", "程序经验")
        if (rule and len(rule) <= 42)
        else clean_title
    )
    return combo_readable, combo_dims, capability_desc


def _extract_key_conditions(task_id: str, factor_paths: list[str]) -> tuple[list[str], bool]:
    """Extract sorted, deduplicated key factor paths governing ``task_id``.

    Returns ``(conditions, matched)``. If a task declares ``检查路径`` but none appear
    in ``factor_paths``, returns ``([], False)`` so unmatched cases are tracked separately
    instead of collapsing into a bogus shared empty-condition bucket.
    """
    check_prefixes = TASK_META.get(task_id, {}).get("检查路径") or []
    if not check_prefixes:
        fallback = sorted(
            {
                p
                for p in factor_paths
                if p.startswith(
                    (
                        "场景任务 / 业务与应用 / ",
                        "场景任务 / 业务约束 / ",
                        "意图表达 / 信息呈现 / 记忆需求形态",
                    )
                )
            }
        )
        return fallback, bool(fallback)
    matched = sorted(
        {
            p
            for p in factor_paths
            if any(p == pref or p.startswith(pref + " / ") for pref in check_prefixes)
        }
    )
    return matched, bool(matched)


def _canonical_combo_sig(factor_paths: list[str]) -> str:
    """Compute a deterministic canonical signature purely from sorted unique factor_paths."""
    return hashlib.sha256(
        json.dumps(sorted(set(factor_paths)), ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]


def _load_batch_gt_rows(batch_dir: Path) -> dict[str, dict[str, Any]]:
    gt_path = batch_dir / "eval_gt.jsonl"
    if not gt_path.exists():
        return {}
    by_fp: dict[str, dict[str, Any]] = {}
    for line in gt_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        fp = str(row.get("fingerprint") or "")
        if fp:
            by_fp[fp] = row
    return by_fp


def compute_incremental_value_metrics(
    root: Path, *, mode: str | None = None
) -> dict[str, Any]:
    """Compute batch-by-batch incremental value trends and full drilldown payloads.

    If ``mode`` (``"dry_run"`` or ``"use_llm"``) is specified, isolates the historical
    baseline to batches of that mode so dry-run trials do not consume formal novelty.
    """
    total_target_tasks = len(TASK_META)
    with closing(_connect(root)) as db:
        batch_rows = [
            json.loads(r[0]) for r in db.execute("SELECT summary FROM batches ORDER BY rowid ASC")
        ]
        sample_rows = db.execute(
            "SELECT batch_id, fingerprint, factor_paths FROM samples ORDER BY rowid ASC"
        ).fetchall()

    if mode is not None:
        batch_rows = [b for b in batch_rows if b.get("mode") == mode]

    samples_by_batch: dict[str, list[tuple[str, list[str]]]] = {}
    for bid, fp, fp_json in sample_rows:
        samples_by_batch.setdefault(bid, []).append((fp, json.loads(fp_json)))

    seen_combos: set[str] = set()
    seen_tasks: set[str] = set()
    seen_cond_pairs: set[str] = set()
    seen_cap_combos: set[str] = set()
    total_missing_gt = 0
    batch_series: list[dict[str, Any]] = []

    for b_idx, summary in enumerate(batch_rows, 1):
        bid = summary["batch_id"]
        gt_by_fp = _load_batch_gt_rows(root / bid)
        b_samples = samples_by_batch.get(bid, [])

        batch_combo_sigs: set[str] = set()
        new_combo_items: list[dict[str, Any]] = []
        batch_new_tasks: list[dict[str, Any]] = []
        batch_cond_keys: set[str] = set()
        new_cond_items: list[dict[str, Any]] = []
        new_cap_matrix: list[dict[str, Any]] = []
        prev_cum_caps = len(seen_cap_combos)
        missing_gt_count = 0
        unmatched_cond_count = 0

        for fp, paths in b_samples:
            combo_sig = _canonical_combo_sig(paths)
            batch_combo_sigs.add(combo_sig)
            gt_row = gt_by_fp.get(fp)
            if gt_row is None:
                missing_gt_count += 1
                gt_row = {}
            sample_id = str(gt_row.get("persona_id") or fp[:12])
            cases = gt_row.get("stage_b_eval_cases") or []
            case_briefs = [
                {
                    "case_id": c.get("case_id", ""),
                    "task_id": c.get("task_id", ""),
                    "task_title": c.get("task_title", ""),
                    "case_kind": c.get("case_kind", ""),
                    "input_modality": c.get("input_modality", "natural_language"),
                    "user_turn1": str(c.get("user_turn1") or ""),
                }
                for c in cases
            ]
            sample_tasks: list[str] = []
            for c in cases:
                for tid in c.get("task_ids") or str(c.get("task_id") or "").split("+"):
                    if tid and tid in TASK_META and tid not in sample_tasks:
                        sample_tasks.append(tid)

            if combo_sig not in seen_combos:
                seen_combos.add(combo_sig)
                highlights = [
                    p
                    for p in paths
                    if p.startswith(
                        (
                            "故事线 / 时间轴 / 历史范围 / ",
                            "场景任务 / 业务与应用 / ",
                            "场景任务 / 业务约束 / 业务数量 / ",
                            "意图表达 / 信息呈现 / 记忆需求形态 / ",
                        )
                    )
                ]
                new_combo_items.append(
                    {
                        "sample_id": sample_id,
                        "combo_sig": combo_sig,
                        "fingerprint": fp[:16],
                        "factor_path_count": len(paths),
                        "highlight_paths": highlights,
                        "associated_tasks": [
                            {"task_id": t, "task_title": TASK_META[t].get("title", t)}
                            for t in sample_tasks
                        ],
                        "cases": case_briefs,
                    }
                )

            for c in cases:
                c_tids = [
                    t
                    for t in (c.get("task_ids") or str(c.get("task_id") or "").split("+"))
                    if t and t in TASK_META
                ]
                for tid in c_tids:
                    title = TASK_META[tid].get("title", tid)
                    if tid not in seen_tasks:
                        seen_tasks.add(tid)
                        batch_new_tasks.append(
                            {
                                "task_id": tid,
                                "task_title": title,
                                "sample_id": sample_id,
                                "case_id": c.get("case_id", ""),
                                "user_turn1": str(c.get("user_turn1") or ""),
                            }
                        )
                    key_conds, is_matched = _extract_key_conditions(tid, paths)
                    if not is_matched:
                        unmatched_cond_count += 1
                        continue
                    cond_sig = hashlib.sha256(
                        json.dumps([tid, key_conds], ensure_ascii=False).encode("utf-8")
                    ).hexdigest()[:16]
                    batch_cond_keys.add(cond_sig)
                    if cond_sig not in seen_cond_pairs:
                        seen_cond_pairs.add(cond_sig)
                        new_cond_items.append(
                            {
                                "condition_id": cond_sig,
                                "task_id": tid,
                                "task_title": title,
                                "key_conditions": key_conds,
                                "sample_id": sample_id,
                                "case_id": c.get("case_id", ""),
                                "case_kind": c.get("case_kind", ""),
                                "user_turn1": str(c.get("user_turn1") or ""),
                            }
                        )
                    combo_readable, combo_dims, cap_desc = _translate_capability_row(
                        c, paths, tid, title
                    )
                    cap_key = f"{combo_readable}|{cap_desc}"
                    if cap_key not in seen_cap_combos:
                        seen_cap_combos.add(cap_key)
                        new_cap_matrix.append(
                            {
                                "combo_readable": combo_readable,
                                "combo_dims": combo_dims,
                                "capability_desc": cap_desc,
                                "task_title": title,
                                "sample_id": sample_id,
                                "case_id": c.get("case_id", ""),
                                "user_turn1": str(c.get("user_turn1") or ""),
                            }
                        )

        total_missing_gt += missing_gt_count
        b_combo_cnt = len(batch_combo_sigs)
        b_cond_cnt = len(batch_cond_keys)
        cur_cum_caps = len(seen_cap_combos)
        exp_rate = (
            round((cur_cum_caps - prev_cum_caps) / prev_cum_caps, 4)
            if prev_cum_caps > 0
            else None
        )
        max_cos = ((summary.get("qc") or {}).get("gate3_embedding_dedup") or {}).get("max_cosine")
        batch_series.append(
            {
                "batch_index": b_idx,
                "batch_id": bid,
                "batch_label": f"第 {b_idx} 批 ({bid[:8]})",
                "created_at": summary.get("created_at", ""),
                "mode": summary.get("mode", "dry_run"),
                "batch_samples": len(b_samples),
                "batch_cases": summary.get("batch_cases", 0),
                "batch_events": summary.get("batch_events", 0),
                "missing_gt_count": missing_gt_count,
                "unmatched_condition_count": unmatched_cond_count,
                "metrics_complete": missing_gt_count == 0,
                "combo_novelty_rate": round(len(new_combo_items) / max(b_combo_cnt, 1), 4),
                "new_combo_count": len(new_combo_items),
                "batch_unique_combo_count": b_combo_cnt,
                "cumulative_combos": len(seen_combos),
                "max_cosine": max_cos,
                "task_coverage_rate": round(len(seen_tasks) / max(total_target_tasks, 1), 4),
                "new_task_count": len(batch_new_tasks),
                "cumulative_tasks": len(seen_tasks),
                "total_target_tasks": total_target_tasks,
                "capability_condition_novelty_rate": (
                    round(len(new_cond_items) / b_cond_cnt, 4) if b_cond_cnt else 0.0
                ),
                "new_condition_pair_count": len(new_cond_items),
                "batch_condition_pair_count": b_cond_cnt,
                "cumulative_condition_pairs": len(seen_cond_pairs),
                "new_capability_combo_count": len(new_cap_matrix),
                "cumulative_capability_combos": cur_cum_caps,
                "prev_cumulative_capability_combos": prev_cum_caps,
                "expansion_rate_vs_prev": exp_rate,
                "leaves": summary.get("leaves", 0),
                "leaf_total": summary.get("leaf_total", 0),
                "drilldown": {
                    "new_combos": new_combo_items,
                    "new_tasks": batch_new_tasks,
                    "new_conditions": new_cond_items,
                    "capability_matrix": new_cap_matrix,
                },
            }
        )

    latest = batch_series[-1] if batch_series else None
    return {
        "total_batches": len(batch_series),
        "total_target_tasks": total_target_tasks,
        "mode_filter": mode,
        "metrics_complete": total_missing_gt == 0,
        "missing_gt_count": total_missing_gt,
        "overview": {
            "cumulative_combos": latest["cumulative_combos"] if latest else 0,
            "latest_combo_novelty_rate": latest["combo_novelty_rate"] if latest else 0.0,
            "cumulative_tasks": latest["cumulative_tasks"] if latest else 0,
            "task_coverage_rate": latest["task_coverage_rate"] if latest else 0.0,
            "cumulative_condition_pairs": latest["cumulative_condition_pairs"] if latest else 0,
            "latest_condition_novelty_rate": (
                latest["capability_condition_novelty_rate"] if latest else 0.0
            ),
            "cumulative_capability_combos": latest["cumulative_capability_combos"] if latest else 0,
            "latest_new_capability_combos": latest["new_capability_combo_count"] if latest else 0,
            "latest_expansion_rate": latest["expansion_rate_vs_prev"] if latest else None,
            "latest_max_cosine": latest["max_cosine"] if latest else None,
        },
        "batches": batch_series,
    }


def render_value_report_html(metrics: dict[str, Any]) -> str:
    """Render a standalone offline HTML report with dual light themes, trend SVG, and drilldown."""
    payload = json.dumps(metrics, ensure_ascii=False).replace("<", r"\u003c")
    return f"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="parchment">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>评测集增量覆盖与价值量化报告</title>
<style>
  :root {{
    --bg: #FBF7F0; --card: #FFFFFF; --muted: #F2ECE1; --ink: #1F2328; --sub: #57606A;
    --line: #E3DACB; --accent: #1B6B50; --blue: #1D4ED8; --amber: #B45309;
  }}
  [data-theme="github"] {{
    --bg: #F6F8FA; --card: #FFFFFF; --muted: #F0F3F6; --ink: #1F2328; --sub: #57606A;
    --line: #D0D7DE; --accent: #0969DA; --blue: #1F883D; --amber: #9A6700;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Microsoft YaHei", "PingFang SC", system-ui, sans-serif;
    background: var(--bg); color: var(--ink); line-height: 1.6; }}
  .wrap {{ max-width: 1180px; margin: 0 auto; padding: 24px 20px 48px; }}
  header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    gap: 12px; border-bottom: 1px solid var(--line); padding-bottom: 14px; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 22px; }}
  .sub {{ color: var(--sub); font-size: 13px; margin-top: 4px; }}
  button {{ cursor: pointer; border: 1px solid var(--line); background: var(--card); color: var(--ink);
    padding: 6px 12px; border-radius: 6px; font-size: 13px; }}
  button.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin-bottom: 20px; }}
  .kpi {{ background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }}
  .kpi .lbl {{ font-size: 12px; color: var(--sub); }}
  .kpi .val {{ font-size: 26px; font-weight: 700; margin: 4px 0; }}
  .kpi .hint {{ font-size: 12px; color: var(--sub); }}
  .panel {{ background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 16px 18px; margin-bottom: 18px; }}
  .panel h2 {{ margin: 0 0 12px; font-size: 16px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ border-bottom: 1px solid var(--line); padding: 8px 10px; text-align: left; vertical-align: top; }}
  th {{ background: var(--muted); font-weight: 600; }}
  .tag {{ display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 11px;
    background: var(--muted); color: var(--ink); margin: 2px 4px 2px 0; border: 1px solid var(--line); }}
  .tabs {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }}
  .empty {{ color: var(--sub); text-align: center; padding: 24px; }}
  @media print {{ html, body {{ background: #FFFFFF !important; }} }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>评测集增量覆盖与价值量化报告</h1>
      <div class="sub">按批次对比历史账本，量化组合新增率、评测任务覆盖率与能力验证条件新增率，并支持逐批下钻到新增组合、关联任务与具体评测题。</div>
    </div>
    <div>
      <button id="themeBtn" data-lavish-ui="true">切换主题（暖阳米纸 / GitHub 简洁）</button>
    </div>
  </header>

  <section class="kpis" id="kpis"></section>

  <section class="panel">
    <h2>一、批次增量价值趋势</h2>
    <div id="chart"></div>
  </section>

  <section class="panel">
    <h2>二、按批次指标总览（点击批次下钻）</h2>
    <div id="batchTable"></div>
  </section>

  <section class="panel" id="drillPanel">
    <h2 id="drillTitle">三、批次下钻明细</h2>
    <div class="tabs" id="drillTabs"></div>
    <div id="drillBody"></div>
  </section>
</div>
<script>
const DATA = {payload};
const pct = (v) => (Number(v || 0) * 100).toFixed(1) + '%';
let selectedBatchIdx = DATA.batches.length ? DATA.batches.length - 1 : -1;
let activeTab = 'combos';

document.getElementById('themeBtn').onclick = () => {{
  const root = document.documentElement;
  root.setAttribute('data-theme', root.getAttribute('data-theme') === 'parchment' ? 'github' : 'parchment');
}};

function renderKpis() {{
  const o = DATA.overview;
  const items = [
    ['组合新增率（最新批）', pct(o.latest_combo_novelty_rate), `累计唯一因子组合：${{o.cumulative_combos}}`],
    ['评测任务覆盖率（累计）', pct(o.task_coverage_rate), `已覆盖 ${{o.cumulative_tasks}} / ${{DATA.total_target_tasks}} 项评测任务`],
    ['能力验证条件新增率（最新批）', pct(o.latest_condition_novelty_rate), `累计（任务×关键因子条件）：${{o.cumulative_condition_pairs}}`],
    ['已入库滚动批次', String(DATA.total_batches), '每批均通过确定性、异构审计与向量去重三道门禁'],
  ];
  document.getElementById('kpis').innerHTML = items.map(([l, v, h]) =>
    `<div class="kpi"><div class="lbl">${{l}}</div><div class="val">${{v}}</div><div class="hint">${{h}}</div></div>`
  ).join('');
}}

function renderChart() {{
  const bs = DATA.batches;
  const el = document.getElementById('chart');
  if (!bs.length) {{ el.innerHTML = '<div class="empty">暂无批次数据</div>'; return; }}
  const W = 1040, H = 260, padL = 54, padR = 24, padT = 20, padB = 42;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const xAt = (i) => bs.length === 1 ? padL + plotW / 2 : padL + (i / (bs.length - 1)) * plotW;
  const yAt = (v) => padT + (1 - Math.max(0, Math.min(1, v))) * plotH;
  const series = [
    {{ key: 'combo_novelty_rate', name: '组合新增率', color: '#1B6B50' }},
    {{ key: 'task_coverage_rate', name: '评测任务覆盖率', color: '#1D4ED8' }},
    {{ key: 'capability_condition_novelty_rate', name: '能力验证条件新增率', color: '#B45309' }},
  ];
  let svg = `<svg viewBox="0 0 ${{W}} ${{H}}" style="width:100%;height:auto;display:block">`;
  for (let g = 0; g <= 4; g++) {{
    const y = padT + (g / 4) * plotH;
    svg += `<line x1="${{padL}}" y1="${{y}}" x2="${{W - padR}}" y2="${{y}}" stroke="#E3DACB" stroke-dasharray="3,3"/>`;
    svg += `<text x="${{padL - 8}}" y="${{y + 4}}" text-anchor="end" font-size="11" fill="#57606A">${{100 - g * 25}}%</text>`;
  }}
  series.forEach((s) => {{
    const pts = bs.map((b, i) => `${{xAt(i)}},${{yAt(b[s.key])}}`).join(' ');
    if (bs.length > 1) svg += `<polyline fill="none" stroke="${{s.color}}" stroke-width="2.4" points="${{pts}}"/>`;
    bs.forEach((b, i) => {{
      svg += `<circle cx="${{xAt(i)}}" cy="${{yAt(b[s.key])}}" r="4.5" fill="${{s.color}}"><title>${{b.batch_label}} · ${{s.name}}: ${{pct(b[s.key])}}</title></circle>`;
    }});
  }});
  bs.forEach((b, i) => {{
    svg += `<text x="${{xAt(i)}}" y="${{H - 12}}" text-anchor="middle" font-size="11" fill="#57606A">第${{b.batch_index}}批</text>`;
  }});
  svg += `</svg><div style="display:flex;gap:18px;font-size:12px;margin-top:6px;flex-wrap:wrap">` +
    series.map((s) => `<span><i style="display:inline-block;width:10px;height:10px;border-radius:50%;background:${{s.color}};margin-right:5px"></i>${{s.name}}</span>`).join('') +
    `</div>`;
  el.innerHTML = svg;
}}

function renderBatchTable() {{
  const bs = DATA.batches;
  if (!bs.length) {{ document.getElementById('batchTable').innerHTML = '<div class="empty">暂无批次数据</div>'; return; }}
  document.getElementById('batchTable').innerHTML = `<table><thead><tr>
    <th>批次</th><th>样本 / 题目</th><th>组合新增率</th><th>累计任务覆盖率</th><th>能力验证条件新增率</th><th>操作</th>
  </tr></thead><tbody>` + bs.map((b, i) => `<tr>
    <td><strong>${{b.batch_label}}</strong><div class="sub">${{b.mode}}</div></td>
    <td>${{b.batch_samples}} 样本 / ${{b.batch_cases}} 题</td>
    <td><strong>${{pct(b.combo_novelty_rate)}}</strong>（+${{b.new_combo_count}}，累计 ${{b.cumulative_combos}}）</td>
    <td><strong>${{pct(b.task_coverage_rate)}}</strong>（+${{b.new_task_count}}，累计 ${{b.cumulative_tasks}}/${{b.total_target_tasks}}）</td>
    <td><strong>${{pct(b.capability_condition_novelty_rate)}}</strong>（+${{b.new_condition_pair_count}}/${{b.batch_condition_pair_count}}，累计 ${{b.cumulative_condition_pairs}}）</td>
    <td><button class="${{i === selectedBatchIdx ? 'active' : ''}}" data-lavish-ui="true" onclick="selectBatch(${{i}})">查看下钻</button></td>
  </tr>`).join('') + `</tbody></table>`;
}}

window.selectBatch = (i) => {{ selectedBatchIdx = i; renderBatchTable(); renderDrilldown(); }};
window.selectTab = (t) => {{ activeTab = t; renderDrilldown(); }};

function renderDrilldown() {{
  if (selectedBatchIdx < 0 || !DATA.batches[selectedBatchIdx]) {{
    document.getElementById('drillBody').innerHTML = '<div class="empty">暂无下钻明细</div>';
    return;
  }}
  const b = DATA.batches[selectedBatchIdx];
  const d = b.drilldown;
  document.getElementById('drillTitle').textContent = `三、批次下钻明细 · ${{b.batch_label}}`;
  const tabs = [
    ['combos', `新增因子组合 (${{d.new_combos.length}})`],
    ['tasks', `新增覆盖任务 (${{d.new_tasks.length}})`],
    ['conditions', `新增验证条件对 (${{d.new_conditions.length}})`],
  ];
  document.getElementById('drillTabs').innerHTML = tabs.map(([k, lbl]) =>
    `<button class="${{activeTab === k ? 'active' : ''}}" data-lavish-ui="true" onclick="selectTab('${{k}}')">${{lbl}}</button>`
  ).join('');

  if (activeTab === 'combos') {{
    document.getElementById('drillBody').innerHTML = `<table><thead><tr>
      <th>样本编号 / 指纹</th><th>关键因子路径</th><th>关联评测任务</th><th>具体评测题</th>
    </tr></thead><tbody>` + d.new_combos.map((c) => `<tr>
      <td><strong>${{c.sample_id}}</strong><div class="sub">${{c.fingerprint}} · ${{c.factor_path_count}} 路径</div></td>
      <td>${{c.highlight_paths.map((p) => `<span class="tag">${{p.split(' / ').slice(-2).join(' / ')}}</span>`).join('')}}</td>
      <td>${{c.associated_tasks.map((t) => `<span class="tag">${{t.task_title}}</span>`).join('')}}</td>
      <td>${{c.cases.map((q) => `<div style="margin-bottom:6px"><strong>[${{q.case_id}}]</strong> ${{q.user_turn1}}</div>`).join('')}}</td>
    </tr>`).join('') + `</tbody></table>`;
  }} else if (activeTab === 'tasks') {{
    document.getElementById('drillBody').innerHTML = d.new_tasks.length
      ? `<table><thead><tr><th>任务名称</th><th>代表样本 / 题目</th><th>首轮请求文本</th></tr></thead><tbody>` +
        d.new_tasks.map((t) => `<tr><td><strong>${{t.task_title}}</strong></td><td>${{t.case_id}}</td><td>${{t.user_turn1}}</td></tr>`).join('') +
        `</tbody></table>`
      : '<div class="empty">本批无首次新增任务</div>';
  }} else {{
    document.getElementById('drillBody').innerHTML = d.new_conditions.length
      ? `<table><thead><tr><th>评测任务</th><th>新增关键因子验证条件</th><th>具体评测题</th></tr></thead><tbody>` +
        d.new_conditions.map((x) => `<tr><td><strong>${{x.task_title}}</strong></td><td>${{x.key_conditions.map((p) => `<span class="tag">${{p.split(' / ').slice(-2).join(' / ')}}</span>`).join('')}}</td><td><strong>[${{x.case_id}}]</strong> ${{x.user_turn1}}</td></tr>`).join('') +
        `</tbody></table>`
      : '<div class="empty">本批无新增验证条件对</div>';
  }}
}}

renderKpis(); renderChart(); renderBatchTable(); renderDrilldown();
</script>
</body>
</html>
"""


def write_value_report_html(root: Path, extra_copy: Path | None = None) -> tuple[Path, dict[str, Any]]:
    """Compute value metrics and write standalone HTML report to ``root`` (and optional mirror)."""
    metrics = compute_incremental_value_metrics(root)
    html = render_value_report_html(metrics)
    target = root / "增量覆盖与价值报告.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    if extra_copy is not None:
        extra_copy.parent.mkdir(parents=True, exist_ok=True)
        extra_copy.write_text(html, encoding="utf-8")
    return target, metrics
