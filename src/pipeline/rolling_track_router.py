"""Tiered storyline admission, degrade-to-intent routing, projection dedup, and tag extraction."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from src.assessment_plan.sampling_scheduler import rt

DEFAULT_TRACK_QUOTAS: dict[str, float] = {
    "pure_intent": 0.20,
    "memory_boundary": 0.20,
    "long_storyline": 0.60,
}

TRACK_LABELS_CN: dict[str, str] = {
    "pure_intent": "无历史·意图理解样本",
    "memory_boundary": "基础记忆样本",
    "long_storyline": "记忆演进与综合记忆样本",
}

SAMPLE_TYPE_EVAL_MAPPING: dict[str, dict[str, Any]] = {
    "pure_intent": {
        "label": "无历史·意图理解样本",
        "ratio": 0.20,
        "history_requirement": "无历史事件（空白历史或纯非体验保障其他场景）",
        "target_eval_dimensions": [
            "要素抽取与复杂句法",
            "语用边界与快慢路由",
            "违规驳回、域外与多轮收敛",
        ],
        "case_budget": "2–3 题（跨场景占位 1 题）",
        "default_max_cases": 3,
    },
    "memory_boundary": {
        "label": "基础记忆样本",
        "ratio": 0.20,
        "history_requirement": "有简单历史（平稳习惯基线、偶发未达门槛、仅咨询未执行或纯噪声干扰，无复杂演进）",
        "target_eval_dimensions": [
            "记忆形成（提取）",
            "基础语义记忆",
            "记忆检索",
            "要素抽取与复杂句法",
            "语用边界与快慢路由",
            "违规驳回、域外与多轮收敛",
        ],
        "case_budget": "3–4 题",
        "default_max_cases": 4,
    },
    "long_storyline": {
        "label": "记忆演进与综合记忆样本",
        "ratio": 0.60,
        "history_requirement": "有稳定习惯基线 ＋ 至少 1 个动态演进模块（偏好变更/限期回退、支线、同日多场、卡顿触发、程序经验、干扰）",
        "target_eval_dimensions": [
            "记忆演进（更新）",
            "情景记忆",
            "语义记忆",
            "程序记忆",
            "记忆检索",
            "要素抽取与复杂句法",
            "语用边界与快慢路由",
            "违规驳回、域外与多轮收敛",
        ],
        "case_budget": "6–8 题",
        "default_max_cases": 8,
    },
}


def resolve_max_cases_for_track(track: str, explicit_max_cases: int | None = None) -> int:
    """Resolve per-sample case budget from explicit override or sample-type evaluation mapping."""
    if explicit_max_cases is not None:
        return int(explicit_max_cases)
    spec = SAMPLE_TYPE_EVAL_MAPPING.get(track) or SAMPLE_TYPE_EVAL_MAPPING["memory_boundary"]
    return int(spec["default_max_cases"])

# Precompute bitmask of non-storyline (场景任务 / 交互过程 / 意图表达) leaves for honest accounting
NON_STORYLINE_LEAF_MASK: int = 0
for _idx, _node in enumerate(rt.nodes):
    if not str(_node.get("路径") or "").startswith("故事线 / "):
        NON_STORYLINE_LEAF_MASK |= 1 << _idx


def factor_paths(plan: dict[str, Any]) -> list[str]:
    """Collect all canonical factor-tree paths touched by a routed plan."""
    selected = set(plan["z"])
    for event in plan["history"]:
        selected.update(event)
    for _, actions, expression, _ in plan["turns"]:
        selected.update(actions, expression)
    return sorted({rt.nodes[i]["路径"] for i in selected})


_NOISE_COUNT_MAP: dict[str, int] = {"少量": 1, "中等": 2, "高密度": 3}


def _parse_storyline_signals(f: dict[str, Any], all_paths: list[str]) -> dict[str, Any]:
    """Extract normalized storyline module signals from both plan['f'] and nested factor_paths."""
    story_paths = [p for p in all_paths if p.startswith("故事线 / ")]

    # 1) Interference count & types (scan both plan['f'] and all nested paths)
    raw_nc = f.get("干扰事件数量", 0)
    noise_cnt = (
        _NOISE_COUNT_MAP.get(str(raw_nc), 0) if isinstance(raw_nc, str) else int(raw_nc or 0)
    )
    for p in story_paths:
        if "干扰事件数量 / " in p:
            leaf = p.rsplit(" / ", 1)[-1]
            noise_cnt = max(noise_cnt, _NOISE_COUNT_MAP.get(leaf, 1))
    if noise_cnt == 0 and any("干扰结构 / 有干扰" in p for p in story_paths):
        noise_cnt = 1

    raw_nt = f.get("干扰事件类型", [])
    noise_types = [raw_nt] if isinstance(raw_nt, str) else list(raw_nt or [])
    for p in story_paths:
        if "干扰事件类型 / " in p:
            noise_types.append(p.rsplit(" / ", 1)[-1])
    noise_types = list(dict.fromkeys(t for t in noise_types if t and t != "无")) or ["闲聊"]

    # 2) Preference lifecycle (mutually exclusive: 无偏好形成 / 已形成并保持 / 已形成后演进)
    is_unformed_pref = any("偏好生命周期 / 无偏好形成" in p for p in story_paths)
    is_direct_agree = any("形成来源 / 直接约定" in p for p in story_paths)
    has_pref_change = any(
        "偏好生命周期 / 已形成后演进" in p or "偏好变化方式 / 发生变化" in p for p in story_paths
    )
    is_ttl_change = any("变更期限 / 限期" in p for p in story_paths)

    # 3) Side track, same-day pair, stalling trigger, procedural lifecycle
    has_side_track = (
        any("主线与支线关系 / 存在支线" in p for p in story_paths)
        or str(f.get("主线与支线关系") or "") == "存在支线"
    )
    has_same_day = any("参照方式 / 同日" in p or "同日多场" in p for p in all_paths)
    has_stalling = (
        any("实际运行结果 / 卡顿" in p or "是否覆盖不稳 / 是" in p for p in story_paths)
        or str(f.get("实际运行结果") or "") == "卡顿"
    )

    proc_method = ""
    for p in story_paths:
        if "处理经验 / 历史方法 / " in p:
            proc_method = p.rsplit(" / ", 1)[-1]
            break
    proc_type = ""
    for p in story_paths:
        if "处理经验 / 处理经验类型 / " in p:
            proc_type = p.rsplit(" / ", 1)[-1]
            break
    has_proc = any(
        "处理经验生命周期 / 已沉淀并保持" in p or "处理经验生命周期 / 已沉淀后变更" in p
        for p in story_paths
    )
    has_proc_change = any("处理经验生命周期 / 已沉淀后变更" in p for p in story_paths)

    return {
        "story_paths": story_paths,
        "noise_cnt": noise_cnt,
        "noise_types": noise_types,
        "is_unformed_pref": is_unformed_pref,
        "is_direct_agree": is_direct_agree,
        "has_pref_change": has_pref_change,
        "is_ttl_change": is_ttl_change,
        "has_side_track": has_side_track,
        "has_same_day": has_same_day,
        "has_stalling": has_stalling,
        "has_proc": has_proc,
        "has_proc_change": has_proc_change,
        "proc_method": proc_method or "高密场馆优先保流畅降一档",
        "proc_type": proc_type or "异常避错",
    }


def intent_projection_fingerprint(all_paths: list[str]) -> str:
    """Compute cross-source dedup fingerprint over (场景任务 + 交互过程 + 意图表达) only."""
    proj = sorted(p for p in all_paths if not p.startswith("故事线 / "))
    return hashlib.sha256(json.dumps(proj, ensure_ascii=False).encode("utf-8")).hexdigest()


def is_zero_history_viable(all_paths: list[str]) -> bool:
    """Check whether the request can stand alone without dangling history references."""
    if any("记忆需求形态 / 需要记忆" in p for p in all_paths):
        # Allow pure-intent degradation when the request has a standalone path
        if not any("记忆需求形态 / 无需记忆" in p for p in all_paths):
            return False
    if any("是否引用外部或历史信息 / 是" in p for p in all_paths):
        if not any("是否引用外部或历史信息 / 否" in p for p in all_paths):
            return False
    return True


def compute_storyline_richness(
    plan: dict[str, Any], paths: list[str] | None = None
) -> dict[str, Any]:
    """Evaluate storyline viability against the factor-tree minimum memory standard.

    Returns track classification, route_action, contradiction flags, and projection fingerprint:
    - ``long_storyline``: habit formation and at least one dynamic module.
    - ``memory_boundary``: explicit cold-start / weak-freq (1-2) / consult-guard boundary test.
    - ``pure_intent``: blank history or a degraded storyline (0 events,
      storyline leaves NOT credited to coverage).
    """
    all_paths = paths if paths is not None else factor_paths(plan)
    f = plan["f"]
    sig = _parse_storyline_signals(f, all_paths)
    story_paths = sig["story_paths"]

    is_pure_other_scene = (
        f.get("业务与应用") in rt.PLACEHOLDER_DOMAINS and f.get("场景跨度") != "跨大场景多业务"
    )
    is_blank = (
        f.get("历史范围") == "空白"
        or any("历史范围 / 空白" in p for p in story_paths)
        or is_pure_other_scene
    )
    raw_rep = f.get("有效重复次数", 0)
    repeats = (
        {"零次": 0, "偶发未达门槛": 2, "刚达门槛": 3, "稳定高频": 4}.get(raw_rep, 1)
        if isinstance(raw_rep, str)
        else int(raw_rep or 0)
    )
    is_consult_only = f.get("事件执行状态") == "仅咨询"
    is_unformed_pref = sig["is_unformed_pref"]
    is_weak_freq = any("偶发未达门槛" in p for p in story_paths) or (
        is_unformed_pref and 0 < repeats <= 2
    )
    is_dual_source = f.get("事件证据来源") == "对话与单据"
    is_direct_agree = sig["is_direct_agree"]
    has_init_pref = any(
        "初始偏好 / 已有默认偏好" in p or "初始偏好 / 已有条件偏好" in p for p in story_paths
    )
    has_init_proc = any("初始处理经验 / 已有适用经验" in p for p in story_paths)

    # Guard legacy inputs that evolve without first forming a preference.
    pref_change_contradiction = (
        sig["has_pref_change"]
        and is_unformed_pref
        and (not has_init_pref)
        and (not is_direct_agree)
    )
    proc_change_declared = any(
        any(f"处理经验变更 / {w}" in p for w in ("纠正", "停用", "替代")) for p in story_paths
    )
    proc_change_contradiction = (
        proc_change_declared and (not has_init_proc) and (not sig["has_proc"])
    )
    has_contradiction = pref_change_contradiction or proc_change_contradiction

    # Habit-formation baseline: naturally satisfied by 偏好生命周期 / 已形成并保持 or 已形成后演进
    has_habit_baseline = (not is_blank) and (not is_consult_only) and (not is_unformed_pref)
    dynamic_modules: list[str] = []
    if sig["has_pref_change"] and not pref_change_contradiction:
        dynamic_modules.append("preference_change")
    if sig["has_side_track"]:
        dynamic_modules.append("side_track")
    if sig["noise_cnt"] > 0:
        dynamic_modules.append("noise_interference")
    if sig["has_same_day"]:
        dynamic_modules.append("same_day_pair")
    if sig["has_stalling"]:
        dynamic_modules.append("stalling_trigger")
    if sig["has_proc"] and not proc_change_contradiction:
        dynamic_modules.append("procedural_learn")

    modules: list[str] = (["habit_accumulation"] if has_habit_baseline else []) + dynamic_modules
    if not is_blank and is_dual_source:
        modules.append("dual_source_carrier")

    score = len(modules)
    has_boundary_goal = (
        (is_blank and any("记忆需求形态 / 需要记忆" in p for p in all_paths))
        or is_consult_only
        or is_weak_freq
        or (sig["noise_cnt"] > 0 and not has_habit_baseline)
    )
    zero_viable = is_zero_history_viable(all_paths)
    proj_fp = intent_projection_fingerprint(all_paths)

    if is_blank:
        track = "pure_intent"
        route_action = "native_intent"
        degraded = False
    elif has_contradiction:
        # Contradictory storyline cannot form valid memory -> degrade to pure intent if viable
        track = "pure_intent"
        route_action = "degrade_to_intent" if zero_viable else "reject_unviable"
        degraded = True
    elif has_habit_baseline and len(dynamic_modules) >= 1:
        track = "long_storyline"
        route_action = "long_storyline"
        degraded = False
    elif has_boundary_goal or has_habit_baseline:
        # 已有历史且无逻辑矛盾（含命中「无需记忆」的抗干扰对照与跨大场景网络保障背景）均保留真实历史
        track = "memory_boundary"
        route_action = "memory_boundary"
        degraded = False
    else:
        # 既无历史基线又无边界考点的弱组合，降级为纯意图
        track = "pure_intent"
        route_action = "degrade_to_intent" if zero_viable else "reject_unviable"
        degraded = True

    return {
        "track": track,
        "track_cn": TRACK_LABELS_CN[track],
        "route_action": route_action,
        "degraded_to_intent": degraded,
        "has_contradiction": has_contradiction,
        "zero_history_viable": zero_viable,
        "richness_score": score,
        "modules": modules,
        "projection_fp": proj_fp,
        "is_pseudo_weak": route_action == "reject_unviable",
    }


def extract_case_tags(
    case: dict[str, Any], sample_paths: list[str], track: str = ""
) -> dict[str, Any]:
    """Extract normalized structured tags for an eval case (for training/eval data slicing)."""
    gt = case.get("expected_gt") or {}
    slots = gt.get("expected_slots") or {}
    tid = str(case.get("task_id") or "")
    is_multi = (
        any("业务数量 / 多业务" in p for p in sample_paths)
        or "CONCURRENT_PARALLEL" in tid
        or "INDEPENDENT_MULTI" in tid
        or "MULTI" in tid
    )
    intent_count = "多意图(2+)" if is_multi else "单意图(1)"
    req_cnt = int(gt.get("required_memory_count") or 0)
    if req_cnt <= 0:
        mem_demand = "无需记忆"
    elif req_cnt == 1:
        mem_demand = "单条记忆(1条)"
    elif req_cnt == 2:
        mem_demand = "双条记忆(2条)"
    else:
        mem_demand = "多条记忆(≥3条)"

    explicit = (case.get("probe_spec") or {}).get("explicit_slots") or {}
    ood_dom = str(explicit.get("ood_domain") or "")
    cross_domains = (
        "算网助端(toC)",
        "端网意图节能",
        "网内意图",
        "跨大场景多业务",
        "多大场景联合协同",
        "体验保障与算网助端",
        "体验保障与端网节能",
        "体验保障与网内意图",
    )
    is_ood_case = "OOD" in tid or "CHITCHAT" in tid
    scene = str(slots.get("sub_service") or "")
    if ood_dom in cross_domains:
        scene = ood_dom
    elif is_ood_case:
        for d in ("算网助端(toC)", "端网意图节能", "网内意图"):
            if any(d in p for p in sample_paths):
                scene = d
                break
        if not scene:
            scene = "域外"
    elif not scene:
        for p in sample_paths:
            if "意图生成体验保障 / 业务类型 / " in p:
                scene = p.rsplit(" / ", 1)[-1]
                break
        if not scene:
            for d in ("算网助端(toC)", "端网意图节能", "网内意图"):
                if any(d in p for p in sample_paths):
                    scene = d
                    break
        if not scene and any(
            k in p for p in sample_paths for k in ("通用域外请求 / 是", "相邻业务越界 / 是")
        ):
            scene = "域外"

    raw_app = str(slots.get("app_id") or "")
    if not raw_app:
        raw_app = "不适用" if (scene in cross_domains or scene == "域外") else "未指定应用"

    return {
        "record_type": "eval_case",
        "intent_count": intent_count,
        "business_scene": scene or "未指定场景",
        "app_id": raw_app,
        "carrier": "eval_query",
        "input_modality": str(case.get("input_modality") or "natural_language"),
        "memory_demand": mem_demand,
        "memory_categories": list(gt.get("required_recall_categories") or []),
        "event_role": "eval_case",
        "storyline_track": track or "long_storyline",
        "task_id": tid,
        "should_write_memory": "不适用",
    }


def extract_event_tags(ev: dict[str, Any], track: str = "") -> dict[str, Any]:
    """Extract normalized structured tags for a history event (for training data slicing)."""
    lbl = ev.get("structured_label") or {}
    return {
        "record_type": "history_event",
        "intent_count": "单意图(1)",
        "business_scene": str(lbl.get("sub_service") or "未指定场景"),
        "app_id": str(lbl.get("app_id") or "未指定应用"),
        "carrier": str(ev.get("carrier") or "dialogue"),
        "input_modality": str(ev.get("input_modality") or "natural_language"),
        "memory_demand": "历史写入样本",
        "memory_categories": [],
        "event_role": str(ev.get("event_role") or "main_track"),
        "storyline_track": track or "long_storyline",
        "task_id": "",
        "should_write_memory": "应写入"
        if bool(lbl.get("should_write_memory", True))
        else "不写入(防污染)",
    }


def matches_label_filters(tags: dict[str, Any], filters: dict[str, Any] | None) -> bool:
    """Return True iff ``tags`` satisfies all non-empty structured label filter criteria."""
    if not filters:
        return True
    for key, expected in filters.items():
        if expected is None or expected == "" or expected == []:
            continue
        actual = tags.get(key)
        allowed = expected if isinstance(expected, (list, tuple, set)) else [expected]
        allowed_set = {str(x) for x in allowed if str(x).strip()}
        if not allowed_set:
            continue
        if isinstance(actual, list):
            if not (set(map(str, actual)) & allowed_set):
                return False
        elif str(actual) not in allowed_set:
            return False
    return True
