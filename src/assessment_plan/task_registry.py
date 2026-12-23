"""Task tree and explicit task relation registry for assessment planning."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .factors import TASKS

logger = logging.getLogger(__name__)

_CONFIG_DIR = Path(__file__).resolve().parents[2] / "configs" / "assessment_plan"


def _load_json(name: str) -> dict[str, Any]:
    return json.loads((_CONFIG_DIR / name).read_text(encoding="utf-8-sig"))


TASK_TREE: dict[str, Any] = _load_json("task_tree.json")
TASK_RELATIONS: dict[str, Any] = _load_json("task_relations.json")


def _build_indexes() -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    task_meta: dict[str, dict[str, Any]] = {}
    branch_meta: dict[str, dict[str, Any]] = {}
    for l1 in TASK_TREE["levels"]:
        for l2 in l1["branches"]:
            branch_meta[l2["id"]] = {
                "l1_id": l1["id"],
                "l1_name": l1["name"],
                "l2_id": l2["id"],
                "l2_name": l2["name"],
                "group": l2["group"],
                "pool": l1["pool"],
                "task_ids": [t["id"] for t in l2["tasks"]],
            }
            for task in l2["tasks"]:
                task_meta[task["id"]] = {
                    "id": task["id"],
                    "title": task["title"],
                    "l1_id": l1["id"],
                    "l1_name": l1["name"],
                    "l2_id": l2["id"],
                    "l2_name": l2["name"],
                    "group": l2["group"],
                    "pool": l1["pool"],
                    "polarity": task["polarity"],
                    "eval_mode": task["eval_mode"],
                    "path": f"{l1['name']} / {l2['name']} / {task['title']}",
                }
    return task_meta, branch_meta


TASK_META, BRANCH_META = _build_indexes()


def task_lineage(task_id: str) -> dict[str, Any]:
    """Return 3-level tree lineage metadata for a task."""
    return TASK_META[task_id]


def task_branch(task_id: str) -> str:
    """Return L2 capability branch ID for a task."""
    return TASK_META[task_id]["l2_id"]


def paired_partners(task_id: str, *, same_history_only: bool = False) -> list[dict[str, Any]]:
    """Return paired control definitions containing the given task."""
    out: list[dict[str, Any]] = []
    for pair in TASK_RELATIONS["paired_controls"]:
        if task_id not in pair["tasks"]:
            continue
        if same_history_only and not pair.get("same_history_ok", False):
            continue
        out.append(pair)
    return out


def relations_for(task_ids: set[str] | list[str]) -> dict[str, list[dict[str, Any]]]:
    """Return all relation types active for a given set of task IDs."""
    id_set = set(task_ids)
    reuses = [
        {
            **grp,
            "active_tasks": [t for t in grp["tasks"] if t in id_set],
            "active_titles": [TASK_META[t]["title"] for t in grp["tasks"] if t in id_set],
        }
        for grp in TASK_RELATIONS["history_reuse"]
        if sum(1 for t in grp["tasks"] if t in id_set) >= 2
    ]
    pairs = [
        {
            **pair,
            "active_tasks": [t for t in pair["tasks"] if t in id_set],
            "active_titles": [TASK_META[t]["title"] for t in pair["tasks"] if t in id_set],
            "complete": all(t in id_set for t in pair["tasks"]),
        }
        for pair in TASK_RELATIONS["paired_controls"]
        if any(t in id_set for t in pair["tasks"])
    ]
    mutexes = [
        {
            **rule,
            "active_a": [t for t in rule["tasks_a"] if t in id_set],
            "active_b": [t for t in rule["tasks_b"] if t in id_set],
        }
        for rule in TASK_RELATIONS["mutex"]
        if any(t in id_set for t in rule["tasks_a"]) and any(t in id_set for t in rule["tasks_b"])
    ]
    return {
        "history_reuse": reuses,
        "paired_controls": pairs,
        "mutex": mutexes,
    }


def validate_registry() -> list[str]:
    """Validate 65-task tree completeness and relation graph consistency."""
    errors: list[str] = []
    seen: list[str] = []
    for l1 in TASK_TREE["levels"]:
        for l2 in l1["branches"]:
            for task in l2["tasks"]:
                seen.append(task["id"])
    if len(seen) != len(set(seen)):
        errors.append("任务树中存在重复任务编号")
    missing = set(TASKS) - set(seen)
    extra = set(seen) - set(TASKS)
    if missing:
        errors.append(f"任务树遗漏任务: {sorted(missing)}")
    if extra:
        errors.append(f"任务树存在未知任务: {sorted(extra)}")

    known = set(TASKS)
    for grp in TASK_RELATIONS["history_reuse"]:
        bad = [t for t in grp["tasks"] if t not in known]
        if bad:
            errors.append(f"复用组 {grp['group_id']} 引用未知任务: {bad}")
    for pair in TASK_RELATIONS["paired_controls"]:
        bad = [t for t in pair["tasks"] if t not in known]
        if bad or len(pair["tasks"]) != 2:
            errors.append(f"成组对照 {pair['pair_id']} 定义无效: {pair['tasks']}")
    for rule in TASK_RELATIONS["mutex"]:
        bad = [t for t in rule["tasks_a"] + rule["tasks_b"] if t not in known]
        overlap = set(rule["tasks_a"]) & set(rule["tasks_b"])
        if bad:
            errors.append(f"互斥规则 {rule['mutex_id']} 引用未知任务: {bad}")
        if overlap:
            errors.append(f"互斥规则 {rule['mutex_id']} 两侧重叠: {sorted(overlap)}")

    if errors:
        logger.warning("Task registry validation failed: %s", errors)
    return errors
