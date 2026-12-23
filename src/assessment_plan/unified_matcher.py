"""Unified Stage-2 task matching combining flat predicates, task tree, and task relations."""

from __future__ import annotations

import logging
from collections import Counter, defaultdict
from typing import Any

from .factors import RULES, TASKS, business_constraints
from .planner import HISTORY_KEYS, base_cost, candidates, event_count, span_days, thresholds
from .task_registry import BRANCH_META, TASK_META, relations_for

logger = logging.getLogger(__name__)

_EXP_PACK_TO_EVIDENCE: dict[str, str] = {
    "经验1": "大型场馆提前预热",
    "经验2": "开播前对词走微信视频通话",
    "经验3": "例行周会遇法定节假日顺延",
    "经验4": "正式路演过滤临时短单",
    "经验5": "连麦嘉宾按开直播保上行",
    "经验6": "高密场馆主动保流畅抗丢包",
}


def _check_experience_evidence(
    f: dict[str, Any],
    task_id: str,
    tree_context: dict[str, Any] | None,
) -> str | None:
    """Unify experience-evidence checking previously split across routing.py and incremental.py."""
    task = TASKS[task_id]
    exp_keys = [k for k in task["history"] if k.startswith("经验") and k[-1].isdigit()]
    if not exp_keys:
        return None
    if f.get("历史范围") == "已有" and f.get("处理经验类型") not in (None, "业务处置"):
        return f"处理经验类型需业务处置，当前{f.get('处理经验类型')}"
    if not tree_context:
        return None
    expected = tree_context.get("exp_evidence_by_task", {}).get(task_id)
    if not expected:
        expected = _EXP_PACK_TO_EVIDENCE.get(exp_keys[0])
    if not expected:
        return None
    actual_method = f.get("历史方法")
    if actual_method is not None and actual_method != expected:
        return f"历史经验方法需{expected}，当前{actual_method}"
    selected_names = tree_context.get("selected_node_names")
    if selected_names is not None and expected not in selected_names:
        return f"因子树未命中对应经验节点（需{expected}）"
    return None


def match_features(
    f: dict[str, Any],
    profile: dict[str, Any] | None = None,
    *,
    tree_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run unified Stage-2 matching for a valid feature combination.

    Returns feasible tasks (enriched with 3-level task tree lineage), eliminated reasons,
    covered capability branches, active 4-type task relations, and build constraints.
    """
    prof = dict(profile or {})
    prof.setdefault("activity", "medium")
    prof.setdefault("pool", "regular")

    eliminated: dict[str, list[str]] = {}
    feasible: list[dict[str, Any]] = []
    for item in candidates(f, prof, eliminated):
        code = item["id"]
        exp_err = _check_experience_evidence(f, code, tree_context)
        if exp_err:
            eliminated[code] = [exp_err]
            continue
        meta = TASK_META[code]
        enriched = {
            **item,
            "l1_id": meta["l1_id"],
            "l1_name": meta["l1_name"],
            "l2_id": meta["l2_id"],
            "l2_name": meta["l2_name"],
            "group": meta["group"],
            "polarity": meta["polarity"],
            "eval_mode": meta["eval_mode"],
            "tree_path": meta["path"],
        }
        feasible.append(enriched)

    feasible_ids = [x["id"] for x in feasible]
    branch_map: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in feasible:
        branch_map[item["l2_id"]].append(
            {"id": item["id"], "title": item["title"], "track": item["track"], "polarity": item["polarity"]}
        )

    hit_branches = [
        {
            "l1_id": BRANCH_META[b_id]["l1_id"],
            "l1_name": BRANCH_META[b_id]["l1_name"],
            "l2_id": b_id,
            "l2_name": BRANCH_META[b_id]["l2_name"],
            "group": BRANCH_META[b_id]["group"],
            "feasible_count": len(tasks_in_branch),
            "total_in_branch": len(BRANCH_META[b_id]["task_ids"]),
            "tasks": tasks_in_branch,
        }
        for b_id, tasks_in_branch in sorted(branch_map.items())
    ]

    story = {k: v for k, v in f.items() if k in HISTORY_KEYS}
    bg_packs, floor = base_cost(story)
    merged_packs = Counter(bg_packs)
    for item in feasible:
        merged_packs |= Counter(item["packs"])

    biz_info = (
        business_constraints(f, prof)
        if f.get("目标应用") in RULES["app_catalog"] and f.get("子业务类型")
        else {"说明": "非业务办理场景（如闲聊或域外请求），无业务目录约束"}
    )
    constraints = {
        "thresholds": thresholds(prof),
        "business": biz_info,
        "story_min_events": event_count(bg_packs, floor),
        "story_min_days": span_days(story),
        "story_base_packs": dict(bg_packs),
        "union_packs_if_all": dict(merged_packs),
    }

    return {
        "pool": prof["pool"],
        "activity": prof["activity"],
        "feasible": feasible,
        "feasible_ids": feasible_ids,
        "eliminated": {
            k: {
                "title": TASK_META[k]["title"],
                "l2_name": TASK_META[k]["l2_name"],
                "reasons": reasons,
            }
            for k, reasons in eliminated.items()
        },
        "hit_branches": hit_branches,
        "relations": relations_for(feasible_ids),
        "constraints": constraints,
    }
