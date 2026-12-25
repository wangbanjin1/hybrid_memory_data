"""History-anchored multi-task combination planner for rolling evaluation samples.

Unlocks ONLY explicit request-side condition keys when evaluating which memory tasks
a sampled storyline can support, enforces mutex + recall-category non-conflict +
independent history-evidence sufficiency, and allocates structured case specs within
``max_cases``.
"""

from __future__ import annotations

import itertools
import json
from typing import Any

from src.assessment_plan import planner
from src.assessment_plan.sampling_scheduler import Sample, rt
from src.pipeline.config import REPO_ROOT
from src.pipeline.material_pool import DEFAULT_DOMAIN_PACK

_TASKS_PATH = REPO_ROOT / "configs" / "assessment_plan" / "tasks.json"
TASK_META: dict[str, dict[str, Any]] = json.loads(_TASKS_PATH.read_text("utf-8"))

# Explicit allowlist of request-side condition keys unlocked when estimating
# what tasks a storyline can support. Any unknown/storyline key stays enforced.
_REQUEST_SIDE_UNLOCK_KEYS: frozenset[str] = frozenset(
    {
        "目标应用",
        "子业务类型",
        "业务类型",
        "业务数量",
        "业务组合",
        "业务合法性",
        "时间合法性",
        "时间要素组合",
        "时间段数量",
        "时间参考基准",
        "时间调整方式",
        "节假日",
        "开始要求",
        "参数合法性",
        "参数数量",
        "参数约束形式",
        "参数类型",
        "参数边界",
        "参数参考基准",
        "参数适用范围",
        "画质要求",
        "降档例外",
        "场馆",
        "会议用途",
        "直播角色",
        "变更对比",
        "交互模式",
        "并列提出需求",
        "修改需求",
        "反问",
        "参照方式",
        "P1",
        "P2",
        "P3",
        "P4",
        "P5",
        "诉求主干",
        "信息呈现",
        "复杂表达",
        "节奏噪声",
        "句式修饰",
        "记忆需求形态",
    }
)

_MEMORY_PREFIXES = ("M1_", "M2_", "F1_", "F2_", "F3_")
_PURE_INTENT_PREFIXES = ("I1_", "I2_", "I3_")
_HOLDOUT_PREFIXES = ("E4_",)


def are_tasks_compatible(task_ids: tuple[str, ...] | list[str]) -> bool:
    """Return True iff tasks have no mutex conflict and no required/forbidden recall overlap."""
    merged_mutex: dict[str, Any] = {}
    req_cats: set[str] = set()
    forb_cats: set[str] = set()
    for tid in task_ids:
        meta = TASK_META.get(tid, {})
        for key, val in (meta.get("mutex") or {}).items():
            if key in merged_mutex and merged_mutex[key] != val:
                return False
            merged_mutex[key] = val
        req_cats.update(meta.get("必须召回类别", []))
        forb_cats.update(meta.get("禁止召回类别", []))
    return not (req_cats & forb_cats)


def _storyline_supports_task(plan: dict[str, Any], meta: dict[str, Any]) -> bool:
    """Check all non-request-side conditions and history mutex against the sample storyline."""
    f = plan["f"]
    lim = rt.base[plan["act"]]
    mutex = meta.get("mutex") or {}
    if "历史" in mutex and mutex["历史"] != f.get("历史范围"):
        return False
    if meta.get("history") and f.get("历史范围") == "空白":
        return False
    story_conds = {
        k: v for k, v in (meta.get("conditions") or {}).items() if k not in _REQUEST_SIDE_UNLOCK_KEYS
    }
    story_f = {
        **f,
        "P2": "P2_002",
        "P3": "P3_001",
        "时间合法性": "有效",
        "参数合法性": "合法",
        "业务合法性": "白名单内",
        "时间参考基准": "当前时刻",
        "参数参考基准": "当前配置值",
    }
    story_task = {**meta, "modes": [], "cost": 0, "conditions": story_conds}
    return next(planner.matches(story_f, story_task, lim), None) is None


def supported_tasks_for_storyline(
    plan: dict[str, Any], has_history: bool
) -> tuple[list[str], list[str]]:
    """Return ``(single_memory_tasks, pure_intent_tasks)`` supported by the storyline."""
    f = plan["f"]
    is_blank = f.get("历史范围") == "空白" or not has_history
    is_placeholder = bool(f.get("是否跨场景占位")) or (
        f.get("业务与应用") in rt.PLACEHOLDER_DOMAINS or f.get("场景跨度") == "跨大场景多业务"
    )
    pure_intent = [
        tid
        for tid, meta in TASK_META.items()
        if tid.startswith(_PURE_INTENT_PREFIXES)
        and not tid.startswith(_HOLDOUT_PREFIXES)
        and not meta.get("dependent", False)
        and _storyline_supports_task(plan, meta)
    ]
    if is_blank or is_placeholder:
        if f.get("历史范围") == "空白" and not is_placeholder and "F2_NEG_COLD_START" in TASK_META:
            pure_intent = ["F2_NEG_COLD_START", *pure_intent]
        return [], pure_intent

    app_id = str(f.get("目标应用") or "")
    sub_svc = str(f.get("子业务类型") or "")

    def _app_compatible_for_storyline(tid: str) -> bool:
        if "SUB_APP" in tid and app_id not in ("douyin_live", "bilibili_vod", "weixin_voip"):
            return False
        if "FORMAL_ROADSHOW" in tid and sub_svc not in ("会议", "开直播", "视频通话"):
            return False
        return True

    memory_tasks = [
        tid
        for tid, meta in TASK_META.items()
        if tid.startswith(_MEMORY_PREFIXES)
        and not tid.startswith(_HOLDOUT_PREFIXES)
        and tid != "F2_NEG_COLD_START"
        and int(meta.get("cost", 0) or 0) > 0
        and _app_compatible_for_storyline(tid)
        and _storyline_supports_task(plan, meta)
    ]
    return memory_tasks, pure_intent


def supported_history_check_tasks(plan: dict[str, Any], has_history: bool) -> list[str]:
    """Return Stage A history-node check tasks (cost == 0) supported by the storyline."""
    f = plan["f"]
    is_blank = f.get("历史范围") == "空白" or not has_history
    is_placeholder = bool(f.get("是否跨场景占位")) or (
        f.get("业务与应用") in rt.PLACEHOLDER_DOMAINS or f.get("场景跨度") == "跨大场景多业务"
    )
    if is_blank or is_placeholder:
        return []
    return [
        tid
        for tid, meta in TASK_META.items()
        if tid.startswith(_MEMORY_PREFIXES)
        and not tid.startswith(_HOLDOUT_PREFIXES)
        and int(meta.get("cost", 0) or 0) == 0
        and _storyline_supports_task(plan, meta)
    ]


def classify_memory_combo(task_ids: tuple[str, ...] | list[str]) -> tuple[str, list[str]]:
    """Classify a multi-task memory combo as ``cross_category`` or ``same_category_multi``."""
    cats: list[str] = []
    for tid in task_ids:
        meta = TASK_META.get(tid, {})
        for cat in meta.get("必须召回类别", []) or meta.get("涉及记忆类别", []):
            if cat not in cats:
                cats.append(cat)
    kind = "cross_category" if len(cats) >= 2 else "same_category_multi"
    return kind, cats


def _is_positive_recall_task(tid: str) -> bool:
    meta = TASK_META.get(tid, {})
    return "_NEG_" not in tid and bool(meta.get("必须召回类别"))


def build_compatible_combos(
    memory_tasks: list[str],
    *,
    max_order: int = 3,
    available_evidence_count: int | None = None,
) -> tuple[list[tuple[str, ...]], list[tuple[str, ...]]]:
    """Enumerate compatible 2-task and 3-task positive-recall memory combinations."""
    if max_order < 2:
        return [], []
    recall_pool = [tid for tid in memory_tasks if _is_positive_recall_task(tid)]
    combos2: list[tuple[str, ...]] = []
    combos3: list[tuple[str, ...]] = []
    if available_evidence_count is None or available_evidence_count >= 2:
        combos2 = [c for c in itertools.combinations(recall_pool, 2) if are_tasks_compatible(c)]
    if (
        max_order >= 3
        and len(recall_pool) >= 3
        and (available_evidence_count is None or available_evidence_count >= 3)
    ):
        combos3 = [c for c in itertools.combinations(recall_pool, 3) if are_tasks_compatible(c)]
    return combos2, combos3


def _pick_best_combo(
    combos2: list[tuple[str, ...]],
    combos3: list[tuple[str, ...]],
    counts: dict[str, int],
) -> tuple[str, ...] | None:
    """Pick an under-covered compatible multi-memory combo, balancing 2-task and 3-task tiers."""
    if not combos2 and not combos3:
        return None
    c2_used = sum(v for k, v in counts.items() if k.count("+") == 1)
    c3_used = sum(v for k, v in counts.items() if k.count("+") == 2)
    pool = combos3 if (combos3 and c3_used <= c2_used) else (combos2 or combos3)

    def _score(combo: tuple[str, ...]) -> tuple[int, int, int, tuple[str, ...]]:
        kind, cats = classify_memory_combo(combo)
        combo_key = "+".join(combo)
        return (counts.get(combo_key, 0), 0 if kind == "cross_category" else 1, -len(cats), combo)

    return min(pool, key=_score)


def plan_sample_cases(
    sample: Sample,
    has_history: bool,
    max_cases: int,
    task_counts: dict[str, int] | None = None,
    *,
    valid_evidence_count: int = 0,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Allocate structured case specs within ``max_cases`` plus theoretical cap stats."""
    if max_cases < 1:
        raise ValueError("max_cases 必须为正整数")
    counts = task_counts or {}
    memory_tasks, pure_intent_tasks = supported_tasks_for_storyline(sample.plan, has_history)
    if valid_evidence_count <= 0:
        memory_tasks = [t for t in memory_tasks if "_NEG_" in t]
    combos2, combos3 = build_compatible_combos(
        memory_tasks,
        max_order=3,
        available_evidence_count=valid_evidence_count,
    )
    cap_stats = {
        "single_memory_cap": len(memory_tasks),
        "combo2_cap": len(combos2),
        "combo3_cap": len(combos3),
        "pure_intent_cap": len(pure_intent_tasks),
    }

    matched = [t for i, t in enumerate(rt.tasks) if sample.tasks >> i & 1]
    specs: list[dict[str, Any]] = []
    used_single: set[str] = set()

    if not has_history or not memory_tasks:
        ordered_pure = sorted(
            pure_intent_tasks,
            key=lambda t: (0 if t in matched else 1, counts.get(t, 0), t),
        )
        target_n = min(max_cases, max(2, len(matched)))
        for tid in ordered_pure[:target_n]:
            specs.append(
                {
                    "case_kind": "pure_intent",
                    "task_ids": [tid],
                    "combo_order": 1,
                    "memory_combo_kind": "none",
                }
            )
        return specs, cap_stats

    ordered_mem = sorted(
        memory_tasks,
        key=lambda t: (0 if t in matched else 1, counts.get(t, 0), t),
    )
    first_mem = ordered_mem[0]
    used_single.add(first_mem)
    specs.append(
        {
            "case_kind": "single_memory",
            "task_ids": [first_mem],
            "combo_order": 1,
            "memory_combo_kind": "single",
        }
    )

    if max_cases >= 2:
        combo = _pick_best_combo(combos2, combos3, counts)
        if combo is not None:
            combo_kind, _ = classify_memory_combo(combo)
            specs.append(
                {
                    "case_kind": "multi_memory_combo",
                    "task_ids": list(combo),
                    "combo_order": len(combo),
                    "memory_combo_kind": combo_kind,
                }
            )

    if max_cases >= 3 and pure_intent_tasks:
        ordered_pure = sorted(pure_intent_tasks, key=lambda t: (counts.get(t, 0), t))
        specs.append(
            {
                "case_kind": "pure_intent",
                "task_ids": [ordered_pure[0]],
                "combo_order": 1,
                "memory_combo_kind": "none",
            }
        )

    target_n = min(max_cases, 4 if max_cases >= 4 else max_cases)
    for tid in ordered_mem:
        if len(specs) >= target_n:
            break
        if tid in used_single:
            continue
        used_single.add(tid)
        specs.append(
            {
                "case_kind": "single_memory",
                "task_ids": [tid],
                "combo_order": 1,
                "memory_combo_kind": "single",
            }
        )

    return specs[:max_cases], cap_stats


def kqi_leak_tokens(kqi: dict[str, Any], kqi_text: str) -> list[str]:
    """Build atomic forbidden tokens so partial KQI leaks are also caught."""
    tokens: list[str] = []
    if kqi_text:
        tokens.append(kqi_text)
    if kqi.get("resolution"):
        tokens.append(f"{kqi['resolution']}P")
    if kqi.get("rtt_ms"):
        tokens.append(f"{kqi['rtt_ms']}ms")
    if kqi.get("jitter_ms"):
        tokens.append(f"{kqi['jitter_ms']}ms")
    return list(dict.fromkeys(tokens))


def build_combo_query_and_meta(
    task_ids: list[str],
    app_cn: str,
    sub_service: str,
    venue: str,
    modality: str,
    case_id: str,
    anchor_str: str,
) -> tuple[str, str, dict[str, Any]]:
    """Build a category-aligned multi-memory composite query and merged recall GT."""
    combo_kind, cats = classify_memory_combo(task_ids)
    req_cats: list[str] = []
    forb_cats: list[str] = []
    comp_tasks: list[dict[str, Any]] = []
    for tid in task_ids:
        meta = TASK_META.get(tid, {})
        for c in meta.get("必须召回类别", []):
            if c not in req_cats:
                req_cats.append(c)
        for c in meta.get("禁止召回类别", []):
            if c not in forb_cats:
                forb_cats.append(c)
        comp_tasks.append(
            {
                "task_id": tid,
                "title": meta.get("title", tid),
                "check_rule": meta.get("check", ""),
            }
        )

    # Strictly preserve the storyline's real app & sub_service (never hard-switch app)
    has_crowded = any("CROWDED_VENUE" in tid for tid in task_ids)
    has_time_shift = any("TIME_SHIFT" in tid for tid in task_ids)
    loc = "在人多的大型场馆里" if has_crowded else (f"在{venue}" if venue else "")
    shift_txt = "并比上次记录往后推迟半小时开始，" if has_time_shift else ""
    cat_phrases = {
        "情景记忆": "上次同场景办理记录",
        "语义记忆": "我平时常用的时间和规格习惯",
        "程序记忆": "之前处理卡顿的避坑经验",
    }
    used_phrases = [cat_phrases[c] for c in req_cats if c in cat_phrases] or ["我平时的老规矩"]

    if modality == "semi_structured_3gpp_opt1":
        form = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
            intent_id=f"INT-{case_id}",
            intent_type="体验保障申请",
            intent_description=(
                f"{loc}使用{app_cn}开展{sub_service}，{shift_txt}结合{'与'.join(used_phrases)}综合配置"
            ),
            target_object=f"{app_cn}（{sub_service}）" + (f"@{venue}" if venue else ""),
            constraint=(
                f"{anchor_str} 较上次记录顺延30分钟（时长60分钟）"
                if has_time_shift
                else f"{anchor_str} 20:00-21:00（时长60分钟）"
            ),
            target="按历史记录与个人习惯配置",
            priority="高",
        )
        query = json.dumps(form, ensure_ascii=False)
    elif combo_kind == "same_category_multi":
        query = (
            f"今晚{loc}用{app_cn}做{sub_service}，{shift_txt}请把{used_phrases[0]}里涉及的多项历史要点"
            f"一并按老规矩帮我配上。"
        )
    else:
        query = (
            f"今晚{loc}用{app_cn}做{sub_service}，{shift_txt}请同时结合{'、'.join(used_phrases)}帮我安排保障。"
        )

    extra_gt = {
        "task_ids": list(task_ids),
        "combo_order": len(task_ids),
        "memory_combo_kind": combo_kind,
        "memory_categories": cats,
        "required_memory_count": len(task_ids),
        "required_recall_categories": req_cats,
        "forbidden_recall_categories": forb_cats,
        "component_tasks": comp_tasks,
    }
    return query, "recall_and_fuse_multi_memory", extra_gt
