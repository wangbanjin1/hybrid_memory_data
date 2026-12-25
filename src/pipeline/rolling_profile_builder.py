"""Three-part consistent user profile builder & validator for rolling dataset generation.

Follows the 5-layer architecture:
1. Independent base attributes: selected from the full 300-user raw seed pool via multi-criteria
   scoring (package compatibility, activity tier, app overlap, least-reused rotation).
2. Behavioral profile: derived strictly from the sampled factor combination & history structure
   (dominant apps, active hours, behavior tags — never blindly copied from raw seeds).
3. Simulation settings: consistently completed from interaction mode, expression style, and
   evidence-source isolation (communication personality, cell<->venue map, private aliases).
4. Consistency validation gate: checks 4 hard invariants before storyline/probe generation.
"""

from __future__ import annotations

import logging
import random
from copy import deepcopy
from functools import lru_cache
from typing import Any

from src.pipeline.config import load_config, resolve_repo_path
from src.pipeline.rule_engine import BusinessRuleEngine
from src.pipeline.seed_enricher import enrich_personas
from src.pipeline.seed_loader import load_and_clean_seeds

logger = logging.getLogger(__name__)

_HOURS_BY_PERIOD: dict[str, list[int]] = {
    "白天": [10, 14, 16],
    "晚间": [19, 20, 21],
    "夜间": [22, 23, 0],
}

_TAG_DEFS: dict[str, dict[str, str]] = {
    "multitask_parallel": {
        "id": "multitask_parallel",
        "name": "多任务并行派",
        "category": "使用习惯",
        "prompt_effect": "习惯并行处理多个业务或边传文件边开会，自然出现多业务请求",
    },
    "quality_enthusiast": {
        "id": "quality_enthusiast",
        "name": "画质发烧友",
        "category": "体验容忍度",
        "prompt_effect": "关注高清晰度与画面流畅，常提出高档位分辨率诉求",
    },
    "latency_perfectionist": {
        "id": "latency_perfectionist",
        "name": "低时延强敏感",
        "category": "体验容忍度",
        "prompt_effect": "特别关注时延毫秒数与卡顿掉线，对卡顿敏感",
    },
    "commuter_hopper": {
        "id": "commuter_hopper",
        "name": "高频通勤切站",
        "category": "空间移动",
        "prompt_effect": "在移动或弱覆盖场景下容易切站，对覆盖不稳敏感",
    },
}

_PERSONALITIES: dict[str, dict[str, str]] = {
    "contradictory": {
        "id": "Contradictory",
        "label": "急躁易变型",
        "behavior": "沟通节奏快、遇到安排变化容易中途改口调整画质或时间，以最终改口为准",
    },
    "polite": {
        "id": "PoliteConsultative",
        "label": "温和礼貌型",
        "behavior": "表达礼貌客气，偏好先咨询规则或委婉提出诉求，配合多轮澄清",
    },
    "direct": {
        "id": "DirectPragmatic",
        "label": "务实直爽型",
        "behavior": "目标明确、直奔主题，习惯一次性清晰给出核心诉求与参数",
    },
}


@lru_cache(maxsize=4)
def load_full_persona_pool(seed: int) -> list[dict[str, Any]]:
    """Load the full raw user profile pool (all ~300 users, no max_users=20 truncation)."""
    cfg = load_config()
    cfg["seed"] = seed
    cfg["llm"]["enabled"] = False
    raw_path = resolve_repo_path(cfg["paths"]["raw_profiles"])
    seeds = load_and_clean_seeds(raw_path, max_users=None)
    pool = enrich_personas(seeds, cfg, resolve_repo_path(cfg["paths"]["cache_dir"]))
    logger.info("Loaded full rolling persona base pool: %d users", len(pool))
    return pool


def select_base_seed(
    pool: list[dict[str, Any]],
    plan: dict[str, Any],
    paths: list[str],
    used_counts: dict[str, int] | None,
    rng: random.Random,
) -> dict[str, Any]:
    """Select an independent base seed by package fit, activity, app overlap, and least reuse."""
    f = plan["f"]
    app = f.get("目标应用")
    act = plan.get("act", "medium")
    param_leg = f.get("参数合法性", "合法")
    need_low_pkg = param_leg == "套餐超限"
    need_high_pkg = any("画质" in p or "分辨率" in p for p in paths) and not need_low_pkg
    usage = used_counts or {}

    def _score(p: dict[str, Any]) -> tuple[int, int, int, int, float]:
        sid = str(p.get("source_seed_id", ""))
        reuse_penalty = -usage.get(sid, 0)
        pkg = p.get("package_tier", "normal")
        if need_low_pkg:
            pkg_fit = 2 if pkg == "normal" else 0
        elif need_high_pkg:
            pkg_fit = 2 if pkg in ("vip", "super_vip") else 0
        else:
            pkg_fit = 1
        app_fit = 1 if app and app in (p.get("dominant_apps") or []) else 0
        act_fit = 1 if p.get("activity_tier") == act else 0
        return (reuse_penalty, pkg_fit, app_fit, act_fit, rng.random())

    return max(pool, key=_score)


def _derive_behavior_tags(
    plan: dict[str, Any],
    paths: list[str],
    sig: dict[str, Any],
    has_history: bool,
) -> list[dict[str, str]]:
    """Derive behavioral tags strictly from the sampled factor combination."""
    f = plan["f"]
    tags: list[dict[str, str]] = []
    if f.get("业务数量") == "多业务" or any("业务数量 / 多业务" in p for p in paths):
        tags.append(dict(_TAG_DEFS["multitask_parallel"]))
    if any("画质" in p or "分辨率" in p for p in paths):
        tags.append(dict(_TAG_DEFS["quality_enthusiast"]))
    if sig.get("has_stalling") or any("时延" in p or "卡顿" in p for p in paths):
        tags.append(dict(_TAG_DEFS["latency_perfectionist"]))
    if has_history and any(
        "是否覆盖不稳 / 是" in p or "仅基站" in p or "两者都有" in p for p in paths
    ):
        tags.append(dict(_TAG_DEFS["commuter_hopper"]))
    return tags


def _select_personality(plan: dict[str, Any], paths: list[str]) -> dict[str, str]:
    """Align communication personality with interaction actions & expression modifiers."""
    if any(
        k in p
        for p in paths
        for k in ("修改需求", "纠正错误", "同句即时改口", "明确催促", "显式负面情绪")
    ):
        return dict(_PERSONALITIES["contradictory"])
    if any(
        k in p for p in paths for k in ("使用礼貌用语", "委婉请求对方做事", "咨询规则", "协商方案")
    ):
        return dict(_PERSONALITIES["polite"])
    return dict(_PERSONALITIES["direct"])


def build_consistent_profile(
    base_seed: dict[str, Any],
    uid: str,
    plan: dict[str, Any],
    paths: list[str],
    sig: dict[str, Any],
    has_history: bool,
    rules: BusinessRuleEngine,
    rng: random.Random,
) -> tuple[dict[str, Any], dict[str, str]]:
    """Construct a 3-layer consistent user profile + internal venue map for storyline_engine."""
    f = plan["f"]
    profile = deepcopy(base_seed)

    # 1) Independent base attributes (preserved from base seed; activity aligned to plan)
    profile.update(
        persona_id=uid,
        partition="Eval",
        activity_tier=plan.get("act", profile.get("activity_tier", "medium")),
        e4_enabled=False,
    )

    # 2) Behavioral profile (derived from sampled factors & history)
    app = f.get("目标应用")
    if app not in rules.apps:
        app = profile["dominant_apps"][0]
    other_apps = [a for a in profile["dominant_apps"] if a != app]
    profile["dominant_apps"] = [app, *other_apps[:3]]

    period_slot = f.get("发生时段")
    if period_slot in _HOURS_BY_PERIOD:
        profile["active_hours"] = list(_HOURS_BY_PERIOD[period_slot])
    elif not has_history:
        profile["active_hours"] = []

    profile["behavior_tags"] = _derive_behavior_tags(plan, paths, sig, has_history)

    # 3) Simulation settings (consistent with interaction mode, expression & evidence isolation)
    profile["communication_personality"] = _select_personality(plan, paths)
    internal_loc_map = dict(profile.get("location_mapping_hidden") or {})

    sub = f.get("子业务类型")
    all_aliases = dict(profile.get("private_aliases") or {})
    if sub in ("开直播", "看直播"):
        all_aliases[app] = "我的直播间" if sub == "开直播" else "常看的台"

    uses_alias = has_history and any(
        k in p
        for p in paths
        for k in (
            "私有叫法",
            "初始个人约定",
            "简称对应对象数 / 唯一指向",
            "简称对应对象数 / 多义冲突",
        )
    )
    profile["private_aliases"] = (
        {app: all_aliases[app]} if uses_alias and app in all_aliases else {}
    )

    src = f.get("事件证据来源", "")
    if not has_history or src == "仅单据":
        profile["location_mapping_hidden"] = {}
    else:
        profile["location_mapping_hidden"] = internal_loc_map

    # Explicit traceability: which profile features are determined by the factor selection
    # vs. independently sampled from the 300-user persona pool vs. inactive.
    app_paths = [
        p for p in paths if "业务与应用 / " in p or "目标应用 / " in p or "业务数量 / " in p
    ][:3]
    time_paths = [p for p in paths if "发生时段 / " in p][:2]
    tag_paths = [
        p
        for p in paths
        if any(
            k in p
            for k in (
                "业务数量 / 多业务",
                "画质",
                "分辨率",
                "时延",
                "卡顿",
                "是否覆盖不稳 / 是",
                "仅基站",
                "两者都有",
            )
        )
    ][:4]
    pers_paths = [
        p
        for p in paths
        if any(
            k in p
            for k in (
                "修改需求",
                "纠正错误",
                "同句即时改口",
                "明确催促",
                "显式负面情绪",
                "使用礼貌用语",
                "委婉请求对方做事",
                "咨询规则",
                "协商方案",
            )
        )
    ][:3]
    loc_paths = [
        p for p in paths if "事件证据来源 / " in p or "场所识别线索 / " in p or "历史范围 / " in p
    ][:3]
    alias_paths = [
        p for p in paths if any(k in p for k in ("私有叫法", "初始个人约定", "简称对应对象数 / "))
    ][:3]

    profile["profile_derivation"] = {
        "base_seed_source": base_seed.get("source_seed_id"),
        "behavior_derived_from_factors": True,
        "has_history": has_history,
        "alias_active": uses_alias,
        "location_map_active": bool(profile["location_mapping_hidden"]),
        "factor_determined": [
            {
                "layer": "行为画像（历史与业务推导）",
                "feature": "主/支线常用应用",
                "value": profile["dominant_apps"][:2],
                "evidence_paths": app_paths,
            },
            {
                "layer": "行为画像（历史与业务推导）",
                "feature": "活跃时段",
                "value": [f"{h:02d}:00" for h in profile["active_hours"]]
                if profile["active_hours"]
                else [],
                "evidence_paths": time_paths,
                "active": bool(profile["active_hours"]),
            },
            {
                "layer": "行为画像（历史与业务推导）",
                "feature": "行为特征标签",
                "value": [t["name"] for t in profile["behavior_tags"]],
                "evidence_paths": tag_paths,
                "active": bool(profile["behavior_tags"]),
            },
            {
                "layer": "模拟设定（一致性补充）",
                "feature": "主沟通性格",
                "value": profile["communication_personality"]["label"],
                "evidence_paths": pers_paths,
                "active": True,
            },
            {
                "layer": "模拟设定（一致性补充）",
                "feature": "基站↔场所映射",
                "value": f"已启用（{len(profile['location_mapping_hidden'])} 组）"
                if profile["location_mapping_hidden"]
                else "未启用（置空）",
                "evidence_paths": loc_paths,
                "active": bool(profile["location_mapping_hidden"]),
            },
            {
                "layer": "模拟设定（一致性补充）",
                "feature": "个性化表达映射（私有简称）",
                "value": f"已启用（{len(profile['private_aliases'])} 项）"
                if profile["private_aliases"]
                else "未启用（置空）",
                "evidence_paths": alias_paths,
                "active": bool(profile["private_aliases"]),
            },
        ],
        "pool_independent": [
            {
                "layer": "独立基础属性（画像池选择）",
                "feature": "画像种子",
                "value": base_seed.get("source_seed_id"),
            },
            {
                "layer": "独立基础属性（画像池选择）",
                "feature": "职业与身份",
                "value": profile.get("archetype"),
            },
            {
                "layer": "独立基础属性（画像池选择）",
                "feature": "套餐档位与权限基线",
                "value": f"{profile.get('package_cn')}（受参数合法性约束）",
            },
            {
                "layer": "独立基础属性（画像池选择）",
                "feature": "基础说话风格",
                "value": profile.get("speaking_style"),
            },
        ],
    }
    return profile, internal_loc_map


def validate_profile_consistency(
    profile: dict[str, Any],
    plan: dict[str, Any],
    paths: list[str],
    has_history: bool,
    rules: BusinessRuleEngine,
) -> list[str]:
    """Run hard consistency checks between factor combination and constructed user profile."""
    errors: list[str] = []
    f = plan["f"]

    # Check 1: primary app must exist in business catalog and sit in dominant_apps
    app = f.get("目标应用")
    if app in rules.apps and app not in (profile.get("dominant_apps") or []):
        errors.append(f"app_not_in_dominant_apps:{app}")

    # Check 2: behavioral tag consistency (single-business must not carry multitask tag)
    tag_ids = {t.get("id") for t in (profile.get("behavior_tags") or [])}
    if f.get("业务数量") == "单业务" and "multitask_parallel" in tag_ids:
        errors.append("tag_conflict:single_business_with_multitask_parallel")
    if not has_history and "commuter_hopper" in tag_ids:
        errors.append("tag_conflict:zero_history_with_commuter_hopper")

    # Check 3: location mapping isolation (zero-history or ticket-only must not expose venue map)
    src = f.get("事件证据来源", "")
    if (not has_history or src == "仅单据") and profile.get("location_mapping_hidden"):
        errors.append("isolation_conflict:location_map_present_for_zero_history_or_ticket_only")

    # Check 4: private alias only present when history exists
    if not has_history and profile.get("private_aliases"):
        errors.append("isolation_conflict:private_aliases_present_for_zero_history")

    return errors
