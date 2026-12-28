"""Cumulative 65-task evaluation-point coverage across all rolling batches."""

from __future__ import annotations

import json
import re
from contextlib import closing
from pathlib import Path
from typing import Any, Iterable

from src.pipeline.history_checks import history_checks
from src.pipeline.config import load_config
from src.pipeline.registry_sync import load_effective_registry
from src.pipeline.rolling import _connect

_REPO_ROOT = Path(__file__).resolve().parents[2]
_TASK_TREE_PATH = _REPO_ROOT / "configs" / "assessment_plan" / "task_tree.json"
_INTERNAL_CODE_SUFFIX_RE = re.compile(
    r"[（(]\s*(?:I\d(?:\.\d+)?|M\d|F\d|E\d|NIR)\s*[）)]"
)

_TARGET_RATIOS: dict[str, float] = {
    "natural_language_ratio": 0.70,
    "semi_structured_3gpp_opt1_ratio": 0.30,
    "requires_memory_ratio": 0.70,
    "positive_ratio": 0.70,
    "composite_ratio": 0.25,
}


def _clean_task_title(title: str) -> str:
    return _INTERNAL_CODE_SUFFIX_RE.sub("", str(title or "")).strip()


def _resolve_run_id_map(runs_dir: Path) -> dict[str, str]:
    """Map rolling batch_id (and timestamp tag) -> published run_id under runs/."""
    mapping: dict[str, str] = {}
    if not runs_dir.exists():
        return mapping
    for d in sorted(runs_dir.iterdir()):
        if not d.is_dir() or d.name == "rolling":
            continue
        mf = d / "manifest.json"
        if mf.exists():
            try:
                m = json.loads(mf.read_text(encoding="utf-8"))
                for key in ("rolling_batch_id", "batch_id", "source_batch_id"):
                    val = str(m.get(key) or "").strip()
                    if val:
                        mapping[val] = d.name
            except Exception:
                pass
        ts_match = re.search(r"(\d{8}_\d{6})", d.name)
        if ts_match:
            mapping[ts_match.group(1)] = d.name
    return mapping


def _batch_run_id(summary: dict[str, Any], run_map: dict[str, str]) -> str:
    bid = str(summary.get("batch_id") or "")
    if bid in run_map:
        return run_map[bid]
    created = str(summary.get("created_at") or "")
    digits = re.sub(r"[^0-9]", "", created[:19])
    if len(digits) >= 14:
        ts_key = f"{digits[:8]}_{digits[8:14]}"
        if ts_key in run_map:
            return run_map[ts_key]
    return ""


def _load_batch_users(
    rolling_root: Path, runs_dir: Path, bid: str, run_id: str
) -> list[dict[str, Any]]:
    candidates = [rolling_root / bid / "eval_gt.jsonl"]
    if run_id:
        candidates.append(runs_dir / run_id / "eval_ground_truth" / "Eval.jsonl")
    for p in candidates:
        if p.exists():
            return [
                json.loads(line)
                for line in p.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
    return []


def _aggregate_task_tree(
    by_task: dict[str, list[tuple[dict[str, Any], str]]],
    history=None,
) -> dict[str, Any]:
    if not _TASK_TREE_PATH.exists():
        return {
            "total_tasks": 0,
            "covered_tasks": 0,
            "regular_total": 0,
            "regular_covered": 0,
            "holdout_total": 0,
            "holdout_covered": 0,
            "levels": [],
        }
    tree = json.loads(_TASK_TREE_PATH.read_text(encoding="utf-8"))
    totals = [0, 0, 0, 0, 0, 0]  # total, cov, reg_t, reg_c, hold_t, hold_c
    levels_out: list[dict[str, Any]] = []

    for lv in tree.get("levels") or []:
        pool = str(lv.get("pool") or "regular")
        lv_total = lv_cov = 0
        branches_out: list[dict[str, Any]] = []
        for br in lv.get("branches") or []:
            br_total = br_cov = 0
            tasks_out: list[dict[str, Any]] = []
            for t in br.get("tasks") or []:
                tid = str(t.get("id") or "")
                hits = by_task.get(tid) or []
                checks = (history or {}).get(tid, [])
                cnt = len(hits)
                cov = bool(hits or checks)
                first_case, first_run = hits[0] if hits else (checks[0], checks[0]["run_id"]) if checks else ({}, "")
                br_total += 1
                lv_total += 1
                totals[0] += 1
                if pool == "holdout":
                    totals[4] += 1
                    totals[5] += int(cov)
                else:
                    totals[2] += 1
                    totals[3] += int(cov)
                if cov:
                    br_cov += 1
                    lv_cov += 1
                    totals[1] += 1
                tasks_out.append({
                    "id": tid,
                    "title": _clean_task_title(str(t.get("title") or tid)),
                    "polarity": str(t.get("polarity") or "正向"),
                    "eval_mode": str(t.get("eval_mode") or ""),
                    "count": cnt,
                    "history_checks": checks,
                    "covered": cov,
                    "example_cid": str(first_case.get("case_id") or ""),
                    "example_uid": str(first_case.get("persona_id") or ""),
                    "example_run_id": first_run,
                })
            branches_out.append({
                "name": str(br.get("name") or ""),
                "total": br_total,
                "covered": br_cov,
                "tasks": tasks_out,
            })
        levels_out.append({
            "name": str(lv.get("name") or ""),
            "pool": pool,
            "eval_mode": str(lv.get("eval_mode") or ""),
            "total": lv_total,
            "covered": lv_cov,
            "branches": branches_out,
        })

    return {
        "total_tasks": totals[0],
        "covered_tasks": totals[1],
        "regular_total": totals[2],
        "regular_covered": totals[3],
        "holdout_total": totals[4],
        "holdout_covered": totals[5],
        "levels": levels_out,
    }


def compute_cumulative_task_coverage(
    rolling_root: Path,
    runs_dir: Path,
    *,
    mode: str | None = None,
) -> dict[str, Any]:
    """Compute cumulative 65-task, interaction-mode, and ratio coverage across rolling batches."""
    with closing(_connect(rolling_root)) as db:
        batch_rows = [
            json.loads(r[0]) for r in db.execute("SELECT summary FROM batches ORDER BY rowid ASC")
        ]
    if mode is not None:
        batch_rows = [b for b in batch_rows if b.get("mode") == mode]

    run_map = _resolve_run_id_map(runs_dir)

    def batches():
        for idx, summary in enumerate(batch_rows, 1):
            bid = str(summary.get("batch_id") or "")
            rid = _batch_run_id(summary, run_map)
            yield rid or f"第 {idx} 批", rid, _load_batch_users(rolling_root, runs_dir, bid, rid)

    return summarize_task_batches(batches())


def summarize_task_batches(
    batches: Iterable[tuple[str, str, list[dict[str, Any]]]],
) -> dict[str, Any]:
    """Aggregate task hits using the supplied batch inventory only."""
    by_task: dict[str, list[tuple[dict[str, Any], str]]] = {}
    history = {}
    mode_counts: dict[str, int] = {}
    total_users = 0
    total_cases = 0
    total_events = 0
    nl_cnt = semi_cnt = mem_cnt = pos_cnt = comp_cnt = 0
    batch_labels: list[str] = []

    for label, rid, users in batches:
        batch_labels.append(label)
        total_users += len(users)
        for u in users:
            for check in history_checks(u):
                history.setdefault(check["task_id"], []).append(dict(check, run_id=rid))
            total_events += len(u.get("stage_a_events") or [])
            uid = str(u.get("persona_id") or "")
            for c in u.get("stage_b_eval_cases") or []:
                total_cases += 1
                c_with_uid = {**c, "persona_id": c.get("persona_id") or uid}
                tid = str(c.get("task_id") or c.get("subtype_id") or "").strip()
                if tid:
                    by_task.setdefault(tid, []).append((c_with_uid, rid))
                im = str(c.get("expected_interaction_mode") or "").strip()
                if im:
                    mode_counts[im] = mode_counts.get(im, 0) + 1
                mod = str(c.get("input_modality") or "natural_language")
                if mod == "semi_structured_3gpp_opt1":
                    semi_cnt += 1
                else:
                    nl_cnt += 1
                if c.get("requires_memory"):
                    mem_cnt += 1
                is_neg = str(c.get("polarity") or "positive").lower() == "negative"
                if not is_neg and "_NEG_" not in tid:
                    pos_cnt += 1
                if len(c.get("secondary_dimensions") or []) > 0 or bool(c.get("is_composite")):
                    comp_cnt += 1

    eff_reg = load_effective_registry(load_config())
    modes_out = [
        {
            "code": str(m.get("code") or ""),
            "name": str(m.get("name") or ""),
            "turn_group": str(m.get("turn_group") or ""),
            "count": mode_counts.get(str(m.get("code") or ""), 0),
        }
        for m in (eff_reg.get("interaction_modes") or [])
    ]

    denom = max(total_cases, 1)
    actual_ratios = {
        "natural_language_ratio": round(nl_cnt / denom, 4),
        "semi_structured_3gpp_opt1_ratio": round(semi_cnt / denom, 4),
        "requires_memory_ratio": round(mem_cnt / denom, 4),
        "positive_ratio": round(pos_cnt / denom, 4),
        "composite_ratio": round(comp_cnt / denom, 4),
    }

    return {
        "total_batches": len(batch_labels),
        "batch_labels": batch_labels,
        "total_users": total_users,
        "total_cases": total_cases,
        "total_events": total_events,
        "task_coverage_65": _aggregate_task_tree(by_task, history),
        "interaction_modes": modes_out,
        "actual_ratios": actual_ratios,
        "target_ratios": _TARGET_RATIOS,
    }
