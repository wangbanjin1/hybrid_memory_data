"""Two-level qualitative planning engine:
1) Outer layer: deterministic pairwise covering over qualitative main tiers of core groups.
2) Inner layer: gap-first qualitative element filling within opened group branches (+ single-group stress sweep).
3) Adapter layer: deterministic qualitative-to-numeric translation for seamless ``planner.py`` reuse.
"""

from __future__ import annotations

import itertools as it
import json
import logging
import random
from collections import Counter
from pathlib import Path
from typing import Any

from .factors import DOMAINS, METRICS, RULES, business_constraints
from .orthogonal import approved_values, derive_session_length

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
TIER_MAP_PATH = ROOT / "configs" / "assessment_plan" / "tier_value_mapping.json"
TIER_MAP: dict[str, Any] = json.loads(TIER_MAP_PATH.read_text(encoding="utf-8"))["qualitative_tiers"]

# ── Outer layer: 8 qualitative main-tier axes (zero raw numbers!) ─────────────
OUTER_MAIN_TIERS: dict[str, list[str]] = {
    "历史记录有无": ["空白", "已有"],
    "周期规律主档": ["无周期", "按日", "按周", "按月"],
    "干扰噪声主档": ["无干扰", "有干扰"],
    "偏好变更主档": ["保持", "仅本次例外", "限期临时", "长期修改"],
    "证据来源主档": ["仅单据", "仅对话", "对话与单据"],
    "执行状态主档": ["未执行", "已执行", "已撤销"],
    "业务范围主档": ["单业务合规", "多业务合规", "白名单外", "用途不匹配"],
    "时间与参数主档": ["均合法", "时间异常", "参数异常"],
}

# ── Inner layer: qualitative element domains unlocked by each outer main tier ─
INNER_QUALITATIVE_ELEMENTS: dict[str, list[str]] = {
    "周期适用日期": ["不限", "仅工作日", "仅周末"],
    "周期内时间浮动": ["无浮动", "小幅浮动", "大幅浮动"],
    "周期缺失": ["无缺失", "单次缺失", "连续缺失", "间断缺失"],
    "干扰事件类型": ["闲聊", "假设咨询", "无关业务", "已撤销任务"],
    "干扰密度档位": ["少量干扰", "中等干扰", "高密度干扰"],
    "偏好变化方式": ["明确修改", "逐步迁移", "逐渐弃用", "改回原值"],
    "临时变更叠加": ["无叠加", "部分重叠", "嵌套"],
    "变更影响范围": ["单一场景", "多个指定场景", "全部适用场景"],
    "场所识别线索": ["无", "仅基站", "仅场所名", "两者都有"],
    "跨源事件关联": ["同一场次", "不同场次", "依据不足"],
    "多源证据关系": ["相互印证", "信息互补", "相互冲突"],
    "实际运行结果": ["顺畅", "卡顿", "中断", "结果未知"],
    "历史异常": ["无", "短单", "被动降质"],
    "配置选择方式": ["用户自主选择", "被动调整", "系统默认", "原因未知"],
    "重复频率档位": ["偶发未达门槛", "刚达门槛", "稳定高频"],
    "业务组合": ["同应用多用途", "多应用同类业务", "多应用异类业务"],
    "参数适用范围": ["多业务共享", "各业务独立", "分时段配置"],
    "时间合法性_异常": ["无效时刻", "起止倒置", "时长矛盾"],
    "参数合法性_异常": ["业务不支持", "套餐超限", "约束冲突"],
    "回溯远近档位": ["紧邻上轮", "近距回溯", "中距回溯", "远距回溯"],
    "简称指向清晰度": ["无绑定", "唯一指向", "多义冲突"],
}

_VALID_APP_SUBS: list[tuple[str, str]] = [
    (app, sub) for app, spec in RULES["app_catalog"].items() for sub in spec["sub_services"]
]
_INVALID_APP_SUBS: list[tuple[str, str]] = [
    (app, sub)
    for app, spec in RULES["app_catalog"].items()
    for sub in DOMAINS["子业务类型"]
    if sub not in spec["sub_services"]
]
_MULTI_SUB_APPS: list[tuple[str, str]] = [
    (app, sub)
    for app, spec in RULES["app_catalog"].items()
    if len(spec["sub_services"]) >= 2
    for sub in spec["sub_services"]
]


def is_outer_pair_legal(a_key: str, a_val: str, b_key: str, b_val: str) -> bool:
    """True cross-group business mutex rules on outer main tiers."""
    pair = {a_key: a_val, b_key: b_val}
    if pair.get("历史记录有无") == "空白":
        if pair.get("偏好变更主档") not in (None, "保持"):
            return False
        if pair.get("执行状态主档") == "已执行":
            return False
        if pair.get("周期规律主档") not in (None, "无周期"):
            return False
    if pair.get("执行状态主档") == "未执行" and pair.get("周期规律主档") not in (None, "无周期"):
        return False
    if pair.get("业务范围主档") == "用途不匹配" and pair.get("时间与参数主档") == "参数异常":
        return False
    return True


def is_outer_skeleton_legal(skel: dict[str, str]) -> bool:
    """Check all pairwise cross-group mutex rules on a full outer skeleton."""
    items = list(skel.items())
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if not is_outer_pair_legal(items[i][0], items[i][1], items[j][0], items[j][1]):
                return False
    return True


def all_legal_outer_pairs() -> set[tuple[str, str, str, str]]:
    """Enumerate 100% of legal pairwise main-tier combinations across the 8 outer axes."""
    keys = list(OUTER_MAIN_TIERS.keys())
    pairs: set[tuple[str, str, str, str]] = set()
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            ka, kb = keys[i], keys[j]
            for va in OUTER_MAIN_TIERS[ka]:
                for vb in OUTER_MAIN_TIERS[kb]:
                    if is_outer_pair_legal(ka, va, kb, vb):
                        pairs.add((ka, va, kb, vb))
    return pairs


def generate_outer_covering_array(seed: int = 411) -> list[dict[str, str]]:
    """Deterministically build a compact covering array achieving 100% legal outer pairwise coverage."""
    keys = list(OUTER_MAIN_TIERS.keys())
    uncovered = set(all_legal_outer_pairs())
    # Enumerate all legal full outer skeletons (tiny space: 2*4*2*4*3*3*4*3 = 6,912 -> instant!)
    all_skels = [
        dict(zip(keys, combo, strict=True))
        for combo in it.product(*(OUTER_MAIN_TIERS[k] for k in keys))
        if is_outer_skeleton_legal(dict(zip(keys, combo, strict=True)))
    ]

    chosen: list[dict[str, str]] = []
    while uncovered:
        best_score = -1
        best_skel = None
        # Deterministic scan with slight seed tie-breaker for balanced non-critical values
        for skel in all_skels:
            gain = 0
            for i in range(len(keys)):
                for j in range(i + 1, len(keys)):
                    ka, kb = keys[i], keys[j]
                    if (ka, skel[ka], kb, skel[kb]) in uncovered:
                        gain += 1
            if gain > best_score:
                best_score = gain
                best_skel = skel
        assert best_skel is not None and best_score > 0
        chosen.append(best_skel)
        for i in range(len(keys)):
            for j in range(i + 1, len(keys)):
                ka, kb = keys[i], keys[j]
                uncovered.discard((ka, best_skel[ka], kb, best_skel[kb]))
    return chosen


def _pick_least_used(elem: str, candidates: list[str], usage: Counter) -> str:
    """Gap-first deterministic selector: always pick the least-covered qualitative tier."""
    return min(candidates, key=lambda v: (usage[(elem, v)], candidates.index(v)))


def fill_inner_qualitative(
    skel: dict[str, str],
    usage: Counter,
    rng: random.Random,
) -> dict[str, str]:
    """Fill within-group qualitative elements strictly inside the opened outer main-tier branches."""
    q: dict[str, str] = dict(skel)
    blank = skel["历史记录有无"] == "空白"

    # 1. 周期规律组（含收紧联动：按月/按周默认适用日期=不限，仅按日展开工作日/周末！）
    cyc = skel["周期规律主档"]
    if cyc == "无周期":
        q["周期粒度"] = "无固定周期"
    else:
        q["周期粒度"] = {"按日": "日", "按周": "周", "按月": "月"}[cyc]
        day_pool = ["不限", "仅工作日", "仅周末"] if cyc == "按日" else ["不限"]
        q["周期适用日期"] = _pick_least_used("周期适用日期", day_pool, usage)
        q["周期内时间浮动"] = _pick_least_used("周期内时间浮动", INNER_QUALITATIVE_ELEMENTS["周期内时间浮动"], usage)
        q["周期缺失"] = _pick_least_used("周期缺失", INNER_QUALITATIVE_ELEMENTS["周期缺失"], usage)
        usage[("周期适用日期", q["周期适用日期"])] += 1
        usage[("周期内时间浮动", q["周期内时间浮动"])] += 1
        usage[("周期缺失", q["周期缺失"])] += 1

    # 2. 干扰噪声组
    if skel["干扰噪声主档"] == "无干扰":
        q["干扰事件类型"] = "无"
        q["干扰密度档位"] = "无干扰"
    else:
        q["干扰事件类型"] = _pick_least_used("干扰事件类型", INNER_QUALITATIVE_ELEMENTS["干扰事件类型"], usage)
        q["干扰密度档位"] = _pick_least_used("干扰密度档位", INNER_QUALITATIVE_ELEMENTS["干扰密度档位"], usage)
        usage[("干扰事件类型", q["干扰事件类型"])] += 1
        usage[("干扰密度档位", q["干扰密度档位"])] += 1

    # 3. 偏好变更与有效期组
    chg_tier = skel["偏好变更主档"]
    if chg_tier == "保持":
        q["偏好变化方式"] = "保持"
    else:
        tracks = INNER_QUALITATIVE_ELEMENTS["偏好变化方式"]
        if chg_tier != "长期修改":
            tracks = [name for name in tracks if name not in ("逐步迁移", "逐渐弃用")]
        q["偏好变化方式"] = _pick_least_used("偏好变化方式", tracks, usage)
        q["变更期限"] = {"仅本次例外": "仅本次", "限期临时": "限期", "长期修改": "长期"}[chg_tier]
        q["变更影响范围"] = _pick_least_used("变更影响范围", INNER_QUALITATIVE_ELEMENTS["变更影响范围"], usage)
        usage[("偏好变化方式", q["偏好变化方式"])] += 1
        usage[("变更影响范围", q["变更影响范围"])] += 1
        if chg_tier == "限期临时":
            q["临时变更叠加"] = _pick_least_used("临时变更叠加", INNER_QUALITATIVE_ELEMENTS["临时变更叠加"], usage)
            usage[("临时变更叠加", q["临时变更叠加"])] += 1
        else:
            q["临时变更叠加"] = "无叠加"

    # 4. 多源证据与位置组
    src = skel["证据来源主档"]
    q["事件证据来源"] = src
    if src == "仅单据":
        clue_pool = ["无", "仅基站"]
    elif src == "仅对话":
        clue_pool = ["无", "仅场所名"]
    else:
        clue_pool = ["无", "仅基站", "仅场所名", "两者都有"]
    q["场所识别线索"] = _pick_least_used("场所识别线索", clue_pool, usage)
    usage[("场所识别线索", q["场所识别线索"])] += 1
    if src == "对话与单据":
        q["跨源事件关联"] = _pick_least_used("跨源事件关联", INNER_QUALITATIVE_ELEMENTS["跨源事件关联"], usage)
        usage[("跨源事件关联", q["跨源事件关联"])] += 1
        if q["跨源事件关联"] == "同一场次":
            q["多源证据关系"] = _pick_least_used("多源证据关系", INNER_QUALITATIVE_ELEMENTS["多源证据关系"], usage)
            usage[("多源证据关系", q["多源证据关系"])] += 1

    # 5. 执行状态与选择组
    ex_tier = skel["执行状态主档"]
    if ex_tier == "未执行":
        st_pool = ["待执行"] if src == "仅单据" else ["仅咨询", "待执行"]
        q["事件执行状态"] = rng.choice(st_pool)
        q["重复频率档位"] = "零次"
    else:
        q["事件执行状态"] = "已撤销" if ex_tier == "已撤销" else rng.choice(["生效中", "已结束"])
        q["实际运行结果"] = _pick_least_used("实际运行结果", INNER_QUALITATIVE_ELEMENTS["实际运行结果"], usage)
        usage[("实际运行结果", q["实际运行结果"])] += 1
        if blank:
            q["重复频率档位"] = "零次"
        else:
            q["重复频率档位"] = _pick_least_used("重复频率档位", INNER_QUALITATIVE_ELEMENTS["重复频率档位"], usage)
            usage[("重复频率档位", q["重复频率档位"])] += 1
    if not blank and ex_tier != "未执行":
        anomalies = INNER_QUALITATIVE_ELEMENTS["历史异常"]
        q["历史异常"] = _pick_least_used("历史异常", anomalies, usage)
        usage[("历史异常", q["历史异常"])] += 1
    if q.get("历史异常") == "被动降质":
        q["配置选择方式"] = "被动调整"
    else:
        q["配置选择方式"] = _pick_least_used("配置选择方式", INNER_QUALITATIVE_ELEMENTS["配置选择方式"], usage)
    usage[("配置选择方式", q["配置选择方式"])] += 1

    # 6. 业务与应用范围组
    biz_tier = skel["业务范围主档"]
    if biz_tier == "用途不匹配":
        app, sub = rng.choice(_INVALID_APP_SUBS)
        q["目标应用"], q["子业务类型"], q["业务合法性"], q["业务数量"] = app, sub, "应用与用途不匹配", "单业务"
    elif biz_tier == "白名单外":
        app, sub = rng.choice(_VALID_APP_SUBS)
        q["目标应用"], q["子业务类型"], q["业务合法性"], q["业务数量"] = app, sub, "白名单外", "单业务"
    elif biz_tier == "单业务合规":
        app, sub = rng.choice(_VALID_APP_SUBS)
        q["目标应用"], q["子业务类型"], q["业务合法性"], q["业务数量"] = app, sub, "白名单内", "单业务"
    else:
        combo = _pick_least_used("业务组合", INNER_QUALITATIVE_ELEMENTS["业务组合"], usage)
        app, sub = rng.choice(_MULTI_SUB_APPS if combo == "同应用多用途" else _VALID_APP_SUBS)
        q["目标应用"], q["子业务类型"], q["业务合法性"], q["业务数量"] = app, sub, "白名单内", "多业务"
        q["业务组合"] = combo
        scope = _pick_least_used("参数适用范围", INNER_QUALITATIVE_ELEMENTS["参数适用范围"], usage)
        q["参数适用范围"] = scope
        q["时间段数量"] = "多时间段" if scope == "分时段配置" else "单时间段"
        usage[("业务组合", combo)] += 1
        usage[("参数适用范围", scope)] += 1

    # 7. 时间与参数合法性组
    tp_tier = skel["时间与参数主档"]
    if tp_tier == "时间异常":
        t_err = _pick_least_used("时间合法性_异常", INNER_QUALITATIVE_ELEMENTS["时间合法性_异常"], usage)
        q["时间合法性"] = t_err
        q["时间要素组合"] = "三项齐全" if t_err == "时长矛盾" else "起止时间"
        q["参数合法性"] = "合法"
        usage[("时间合法性_异常", t_err)] += 1
    elif tp_tier == "参数异常":
        p_err = _pick_least_used("参数合法性_异常", INNER_QUALITATIVE_ELEMENTS["参数合法性_异常"], usage)
        q["时间合法性"] = "有效"
        q["参数合法性"] = p_err
        rule = business_constraints({"目标应用": q["目标应用"], "子业务类型": q["子业务类型"]}, {})
        supported = set(rule["required"] + rule["optional"])
        if p_err == "业务不支持":
            unsupported_types = [pt for pt, m in METRICS.items() if m not in supported]
            q["参数类型"] = rng.choice(unsupported_types) if unsupported_types else "分辨率"
        else:
            supported_types = [pt for pt, m in METRICS.items() if m in supported]
            q["参数类型"] = rng.choice(supported_types) if supported_types else "分辨率"
        usage[("参数合法性_异常", p_err)] += 1
    else:
        q["时间合法性"] = "有效"
        q["参数合法性"] = "合法"

    # 8. 回溯远近 & 简称指向清晰度
    q["回溯远近档位"] = _pick_least_used("回溯远近档位", INNER_QUALITATIVE_ELEMENTS["回溯远近档位"], usage)
    usage[("回溯远近档位", q["回溯远近档位"])] += 1
    if blank or src == "仅单据":
        q["简称指向清晰度"] = "无绑定"
    else:
        q["简称指向清晰度"] = _pick_least_used("简称指向清晰度", INNER_QUALITATIVE_ELEMENTS["简称指向清晰度"], usage)
        usage[("简称指向清晰度", q["简称指向清晰度"])] += 1

    # Attach legal interaction & expression (respecting cross-dimension mutexes)
    if q["业务合法性"] == "白名单外":
        q["P2"] = rng.choice(["P2_010", "P2_011", "P2_027", "P2_033"])
    else:
        q["P2"] = rng.choice([v for v in approved_values("P2") if v not in ("P2_025", "P2_026")])
    modes = approved_values("交互模式")
    if q["业务数量"] == "单业务":
        modes = [m for m in modes if m != "I1.2"]
    if q["P2"] == "P2_006":
        modes = [m for m in modes if m != "I1.1"]
    q["交互模式"] = rng.choice(modes)
    q["会话长度"] = derive_session_length(q["交互模式"])
    p3_pool = approved_values("P3")
    if q["交互模式"] == "I1.1":
        p3_pool = [v for v in p3_pool if v not in {"P3_005", "P3_011", "P3_012"}]
    elif q["交互模式"] == "I1.3":
        p3_pool = [v for v in p3_pool if v not in {"P3_002", "P3_003"}]
    q["P3"] = rng.choice(p3_pool)
    q["P1"] = "P1_000"
    q["P4"] = "P4_000"
    q["P5"] = "P5_000"
    return q


def qualitative_to_numeric(q: dict[str, Any], activity: str = "medium") -> dict[str, Any]:
    """Adapt a qualitative two-level plan into numeric fields expected by ``factors.invalid`` and ``planner``."""
    f: dict[str, Any] = {}
    skip_meta = {
        "历史记录有无",
        "周期规律主档",
        "干扰噪声主档",
        "偏好变更主档",
        "证据来源主档",
        "执行状态主档",
        "业务范围主档",
        "时间与参数主档",
        "重复频率档位",
        "干扰密度档位",
        "回溯远近档位",
        "简称指向清晰度",
    }
    for k, v in q.items():
        if k not in skip_meta:
            f[k] = v

    f["历史范围"] = q["历史记录有无"]
    f["有效重复次数"] = TIER_MAP["有效重复次数"]["tiers"][q["重复频率档位"]][activity]
    f["干扰事件数量"] = TIER_MAP["干扰事件数量"]["tiers"][q["干扰密度档位"]][activity]
    if f["历史范围"] == "已有":
        tiers = TIER_MAP["历史回溯距离"]["tiers"]
        f["历史回溯距离"] = tiers[q["回溯远近档位"]][activity]
    f["简称对应对象数"] = TIER_MAP["简称对应对象数"]["tiers"][q["简称指向清晰度"]][activity]
    return f


def generate_complete_two_level_plans(seed: int = 411) -> tuple[list[dict[str, str]], list[dict[str, str]], Counter]:
    """Generate outer covering array + inner gap-first plans with automatic inner-gap closure."""
    rng = random.Random(seed)
    skels = generate_outer_covering_array(seed=seed)
    usage: Counter = Counter()
    plans: list[dict[str, str]] = [fill_inner_qualitative(sk, usage, rng) for sk in skels]

    # Close any remaining inner single-value gaps by appending minimal legal skeletons
    all_inner = [(e, v) for e, vals in INNER_QUALITATIVE_ELEMENTS.items() for v in vals]
    base_legal = next(
        sk for sk in skels if sk["历史记录有无"] == "已有" and sk["证据来源主档"] == "对话与单据" and sk["执行状态主档"] == "已执行"
    )
    for _ in range(10):
        missing = [(e, v) for e, v in all_inner if usage[(e, v)] == 0]
        if not missing:
            break
        elem, _val = missing[0]
        extra_sk = dict(base_legal)
        if elem in ("周期适用日期", "周期内时间浮动", "周期缺失"):
            extra_sk["周期规律主档"] = "按日"
        elif elem in ("干扰事件类型", "干扰密度档位"):
            extra_sk["干扰噪声主档"] = "有干扰"
        elif elem == "偏好变化方式":
            extra_sk["偏好变更主档"] = "长期修改"
        elif elem in ("临时变更叠加", "变更影响范围"):
            extra_sk["偏好变更主档"] = "限期临时"
        elif elem in ("跨源事件关联", "多源证据关系"):
            extra_sk["证据来源主档"] = "对话与单据"
        elif elem in ("业务组合", "参数适用范围"):
            extra_sk["业务范围主档"] = "多业务合规"
        elif elem == "时间合法性_异常":
            extra_sk["时间与参数主档"] = "时间异常"
        elif elem == "参数合法性_异常":
            extra_sk["时间与参数主档"] = "参数异常"
        skels.append(extra_sk)
        q = fill_inner_qualitative(extra_sk, usage, rng)
        if elem == "多源证据关系" and q.get("跨源事件关联") != "同一场次":
            q["跨源事件关联"] = "同一场次"
            v_pick = _pick_least_used("多源证据关系", INNER_QUALITATIVE_ELEMENTS["多源证据关系"], usage)
            q["多源证据关系"] = v_pick
            usage[("多源证据关系", v_pick)] += 1
        plans.append(q)
    return skels, plans, usage


def single_group_stress_sweep(group_name: str, base_skel: dict[str, str], rng: random.Random) -> list[dict[str, str]]:
    """Hold all other groups fixed and monotonically sweep one group's inner qualitative tiers."""
    sweeps: list[dict[str, str]] = []
    if group_name == "周期规律":
        for flt, miss in [("无浮动", "无缺失"), ("小幅浮动", "单次缺失"), ("大幅浮动", "连续缺失")]:
            plan = fill_inner_qualitative(base_skel | {"历史记录有无": "已有", "执行状态主档": "已执行", "周期规律主档": "按日"}, Counter(), rng)
            plan["周期内时间浮动"] = flt
            plan["周期缺失"] = miss
            sweeps.append(plan)
    elif group_name == "干扰噪声":
        for dens in ["无干扰", "少量干扰", "中等干扰", "高密度干扰"]:
            tier = "无干扰" if dens == "无干扰" else "有干扰"
            plan = fill_inner_qualitative(base_skel | {"干扰噪声主档": tier}, Counter(), rng)
            plan["干扰密度档位"] = dens
            if dens == "无干扰":
                plan["干扰事件类型"] = "无"
            sweeps.append(plan)
    elif group_name == "偏好变更":
        for term, ov in [("仅本次例外", "无叠加"), ("限期临时", "无叠加"), ("限期临时", "部分重叠"), ("限期临时", "嵌套")]:
            plan = fill_inner_qualitative(base_skel | {"历史记录有无": "已有", "偏好变更主档": term}, Counter(), rng)
            plan["临时变更叠加"] = ov
            sweeps.append(plan)
    return sweeps
