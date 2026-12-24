"""Orthogonal 3-layer factor schema and conditional-bundle combination generator.

Eliminates structural parent-child false conflicts and isolates unapproved review
tokens while staying 100% compatible with ``factors.invalid`` and ``planner``.
"""

from __future__ import annotations

import logging
import random
from typing import Any

from .factors import CONFIG, DOMAINS, METRICS, RULES, business_constraints

logger = logging.getLogger(__name__)

REVIEW_TOKENS: frozenset[str] = frozenset(CONFIG["review"])

# ── 92-field 3-layer orthogonal classification ────────────────────────────────
BUNDLES: dict[str, dict[str, Any]] = {
    "B1_周期束": {
        "axis": "故事线",
        "fields": ["周期粒度", "周期适用日期", "周期内时间浮动", "周期缺失"],
        "rule": "周期粒度=无固定周期时不展开周期修饰；仅日/周/月周期展开子属性。",
    },
    "B2_干扰束": {
        "axis": "故事线",
        "fields": ["干扰事件类型", "干扰事件数量"],
        "rule": "无干扰锁定(无, 0)；有干扰时类型∈非无且数量∈{1,2,3}。",
    },
    "B3_变更束": {
        "axis": "故事线",
        "fields": ["偏好变化方式", "变更期限", "临时变更叠加", "变更影响范围"],
        "rule": "偏好变化方式=保持时不设期限与叠加；仅限期变更可展开部分重叠/嵌套。",
    },
    "B4_多源证据束": {
        "axis": "故事线",
        "fields": ["事件证据来源", "场所识别线索", "跨源事件关联", "多源证据关系"],
        "rule": "单源不设跨源关系并守位置物理隔离；仅双源且同一场次展开多源证据关系。",
    },
    "B5_执行与选择束": {
        "axis": "故事线",
        "fields": ["事件执行状态", "实际运行结果", "历史异常", "配置选择方式", "有效重复次数"],
        "rule": "仅咨询/待执行不设运行结果且重复次数=0；被动降质锁定被动调整。",
    },
    "B6_业务与范围束": {
        "axis": "场景任务",
        "fields": ["目标应用", "子业务类型", "业务合法性", "业务数量", "业务组合", "参数适用范围", "时间段数量"],
        "rule": "应用与子业务按白名单联动合法性标签；单业务不设多业务组合与多业务参数范围。",
    },
    "B7_时间与参数合法性束": {
        "axis": "场景任务",
        "fields": ["时间合法性", "时间要素组合", "参数类型", "参数合法性"],
        "rule": "时长矛盾锁定三项齐全；参数类型与业务支持度联动参数合法性标签。",
    },
}

CORE_INDEPENDENT: dict[str, list[str]] = {
    "故事线": [
        "历史范围",
        "历史回溯距离",
        "目标时段覆盖",
        "初始偏好",
        "初始个人约定",
        "初始处理经验",
        "简称对应对象数",
        "偏好适用范围",
        "处理经验类型",
        "处理反馈",
        "经验适用条件变化",
        "处理经验变更",
        "重复关系",
        "事件时间关系",
    ],
    "场景任务": [
        "时间参考基准",
        "时间调整方式",
        "参数数量",
        "参数约束形式",
        "参数参考基准",
        "节假日",
        "变更对比",
        "场馆",
        "会议用途",
        "直播角色",
        "开始要求",
        "画质要求",
    ],
    "交互过程": ["交互模式", "并列提出需求", "修改需求", "反问"],
    "意图表达": ["参照方式", "P2", "P3"],
}

OUTER_VARIANTS: dict[str, list[str]] = {
    "故事线": [
        "背景事件分布",
        "初始业务状态",
        "网络限制",
        "主线与支线关系",
        "支线触发原因",
        "支线后续变化",
        "处理经验来源",
        "回执到达顺序",
    ],
    "场景任务": ["时间跨度", "参数边界", "参数调整方式"],
    "交互过程": [
        "提出需求",
        "描述问题",
        "咨询规则",
        "补充信息",
        "选择候选",
        "纠正错误",
        "追加需求",
        "协商方案",
        "指定优先级",
        "撤销需求",
        "切换话题",
        "社交与结束",
        "无法继续",
        "应答方式",
    ],
    "意图表达": ["P1", "P4", "P5"],
}

AUTO_DERIVED: dict[str, str] = {
    "会话长度": "由交互模式首数字唯一派生（I1.*→1轮、I2.*→2轮、I3.*→3轮及以上）",
}


def approved_values(key: str) -> list[Any]:
    """Return approved domain values for ``key`` with review tokens strictly isolated."""
    raw = DOMAINS[key]
    vals = list(raw.keys()) if isinstance(raw, dict) else list(raw)
    return [v for v in vals if v not in REVIEW_TOKENS]


def derive_session_length(mode: str) -> str:
    """Deterministically derive 会话长度 from 交互模式."""
    prefix = mode[1] if len(mode) >= 2 else "1"
    return {"1": "1轮", "2": "2轮", "3": "3轮及以上"}.get(prefix, "1轮")


def field_classification() -> list[dict[str, str]]:
    """Return complete 92-field classification records and verify 100% partition."""
    records: list[dict[str, str]] = []
    seen: set[str] = set()

    for bname, spec in BUNDLES.items():
        for key in spec["fields"]:
            seen.add(key)
            records.append(
                {
                    "field": key,
                    "axis": spec["axis"],
                    "layer": "核心规划层（条件组合束）",
                    "group": bname,
                    "reason": spec["rule"],
                }
            )
    for axis_name, keys in CORE_INDEPENDENT.items():
        for key in keys:
            seen.add(key)
            records.append(
                {
                    "field": key,
                    "axis": axis_name,
                    "layer": "核心规划层（独立正交维）",
                    "group": f"{axis_name}核心维",
                    "reason": "独立影响任务匹配、合法性或容量跨度，保留为核心正交维度。",
                }
            )
    for axis_name, keys in OUTER_VARIANTS.items():
        for key in keys:
            seen.add(key)
            reason = (
                "仅用于下游语言润色或极少数复杂表达标记，不进入核心笛卡尔积。"
                if axis_name == "意图表达"
                else "单因子敏感性试验无规划/过滤/成本影响，剥离至外挂变体层在实例化阶段正交叠加。"
            )
            records.append(
                {
                    "field": key,
                    "axis": axis_name,
                    "layer": "外挂表现变体层",
                    "group": f"{axis_name}外挂变体",
                    "reason": reason,
                }
            )
    for key, rule in AUTO_DERIVED.items():
        seen.add(key)
        records.append(
            {
                "field": key,
                "axis": "交互过程",
                "layer": "自动派生层",
                "group": "规则自动派生",
                "reason": rule,
            }
        )

    expected = set(DOMAINS.keys())
    if seen != expected or len(records) != len(expected):
        missing = sorted(expected - seen)
        extra = sorted(seen - expected)
        raise ValueError(f"Classification mismatch: missing={missing}, extra={extra}")
    return records


# ── Precomputed valid sub-spaces for conditional bundles ──────────────────────
_VALID_APP_SUBS: list[tuple[str, str]] = [
    (app, sub) for app, spec in RULES["app_catalog"].items() for sub in spec["sub_services"]
]
_INVALID_APP_SUBS: list[tuple[str, str]] = [
    (app, sub)
    for app, spec in RULES["app_catalog"].items()
    for sub in DOMAINS["子业务类型"]
    if sub not in spec["sub_services"]
]
_MULTI_SUB_APPS: frozenset[str] = frozenset(
    app for app, spec in RULES["app_catalog"].items() if len(spec["sub_services"]) >= 2
)


def sample_bundles(rng: random.Random, blank_history: bool = False) -> dict[str, Any]:
    """Sample all 7 conditional bundles with zero parent-child structural conflicts."""
    f: dict[str, Any] = {}

    # B6: 业务与范围束
    biz_leg = rng.choices(["白名单内", "白名单外", "应用与用途不匹配"], weights=[0.82, 0.08, 0.10])[0]
    if biz_leg == "应用与用途不匹配":
        app, sub = rng.choice(_INVALID_APP_SUBS)
    else:
        app, sub = rng.choice(_VALID_APP_SUBS)
    f["目标应用"] = app
    f["子业务类型"] = sub
    f["业务合法性"] = biz_leg

    biz_cnt = rng.choice(DOMAINS["业务数量"])
    f["业务数量"] = biz_cnt
    if biz_cnt == "多业务":
        combos = [c for c in DOMAINS["业务组合"] if c != "同应用多用途" or app in _MULTI_SUB_APPS]
        f["业务组合"] = rng.choice(combos)
        scope = rng.choice(DOMAINS["参数适用范围"])
        f["参数适用范围"] = scope
        f["时间段数量"] = "多时间段" if scope == "分时段配置" else rng.choice(DOMAINS["时间段数量"])
    else:
        if rng.random() < 0.35:
            f["时间段数量"] = rng.choice(DOMAINS["时间段数量"])
            if f["时间段数量"] == "多时间段" and rng.random() < 0.5:
                f["参数适用范围"] = "分时段配置"

    # B7: 时间与参数合法性束
    t_leg = rng.choices(DOMAINS["时间合法性"], weights=[0.76, 0.08, 0.08, 0.08])[0]
    f["时间合法性"] = t_leg
    if t_leg == "时长矛盾":
        f["时间要素组合"] = "三项齐全"
    elif rng.random() < 0.4:
        f["时间要素组合"] = rng.choice(DOMAINS["时间要素组合"])

    if biz_leg != "应用与用途不匹配" and rng.random() < 0.65:
        rule = business_constraints(f, {})
        supported = set(rule["required"] + rule["optional"])
        p_type = rng.choice(DOMAINS["参数类型"])
        f["参数类型"] = p_type
        if METRICS[p_type] not in supported:
            f["参数合法性"] = "业务不支持"
        else:
            f["参数合法性"] = rng.choices(["合法", "套餐超限", "约束冲突"], weights=[0.76, 0.12, 0.12])[0]
    else:
        f["参数合法性"] = rng.choices(["合法", "套餐超限", "约束冲突"], weights=[0.80, 0.10, 0.10])[0]

    # B4: 多源证据束
    src = rng.choice(DOMAINS["事件证据来源"])
    f["事件证据来源"] = src
    if src == "仅单据":
        f["场所识别线索"] = rng.choice(["无", "仅基站"])
    elif src == "仅对话":
        f["场所识别线索"] = rng.choice(["无", "仅场所名"])
    else:
        f["场所识别线索"] = rng.choice(DOMAINS["场所识别线索"])
        rel = rng.choice(DOMAINS["跨源事件关联"])
        f["跨源事件关联"] = rel
        if rel == "同一场次":
            f["多源证据关系"] = rng.choice(DOMAINS["多源证据关系"])

    # B5: 执行与选择束
    if blank_history:
        f["历史范围"] = "空白"
        exec_pool = ["待执行", "已撤销"] if src == "仅单据" else ["仅咨询", "待执行", "已撤销"]
        f["事件执行状态"] = rng.choice(exec_pool)
        f["有效重复次数"] = 0
        f["配置选择方式"] = rng.choice(DOMAINS["配置选择方式"])
    else:
        f["历史范围"] = "已有"
        exec_pool = [s for s in DOMAINS["事件执行状态"] if not (src == "仅单据" and s == "仅咨询")]
        st = rng.choice(exec_pool)
        f["事件执行状态"] = st
        f["配置选择方式"] = rng.choice(DOMAINS["配置选择方式"])
        if st in ("仅咨询", "待执行"):
            f["有效重复次数"] = 0
        else:
            f["历史异常"] = rng.choice(DOMAINS["历史异常"])
            if f["历史异常"] == "被动降质":
                f["配置选择方式"] = "被动调整"
            f["实际运行结果"] = rng.choice(DOMAINS["实际运行结果"])
            f["有效重复次数"] = rng.choice(DOMAINS["有效重复次数"])

    # B1: 周期束
    cyc = rng.choices(DOMAINS["周期粒度"], weights=[0.55, 0.15, 0.15, 0.15])[0]
    f["周期粒度"] = cyc
    if cyc != "无固定周期":
        f["周期适用日期"] = rng.choice(DOMAINS["周期适用日期"])
        f["周期内时间浮动"] = rng.choice(DOMAINS["周期内时间浮动"])
        f["周期缺失"] = rng.choice(DOMAINS["周期缺失"])

    # B2: 干扰束
    if rng.random() < 0.45:
        f["干扰事件类型"] = "无"
        f["干扰事件数量"] = 0
    else:
        f["干扰事件类型"] = rng.choice([v for v in DOMAINS["干扰事件类型"] if v != "无"])
        f["干扰事件数量"] = rng.choice([1, 2, 3])

    # B3: 变更束
    if blank_history:
        f["偏好变化方式"] = "保持"
    else:
        chg = rng.choices(DOMAINS["偏好变化方式"], weights=[0.45, 0.15, 0.15, 0.12, 0.13])[0]
        f["偏好变化方式"] = chg
        if chg != "保持":
            term = "长期" if chg in ("逐步迁移", "逐渐弃用") else rng.choice(DOMAINS["变更期限"])
            f["变更期限"] = term
            f["变更影响范围"] = rng.choice(DOMAINS["变更影响范围"])
            f["临时变更叠加"] = rng.choice(DOMAINS["临时变更叠加"]) if term == "限期" else "无叠加"

    return f


def attach_interaction_and_expression(
    f: dict[str, Any],
    rng: random.Random,
    include_outer: bool = True,
) -> dict[str, Any]:
    """Attach orthogonal interaction mode, approved P2/P3, derived session length, and optional outer variants."""
    p2_pool = approved_values("P2")
    p3_pool = approved_values("P3")
    modes = approved_values("交互模式")

    # Respect cross-dimension business mutex on biz_leg / P2 / mode cleanly
    if f.get("业务合法性") == "白名单外":
        p2 = rng.choice(["P2_010", "P2_011", "P2_027", "P2_033"])
    else:
        p2 = rng.choice(p2_pool)
    f["P2"] = p2

    if p2 in ("P2_025", "P2_026"):
        mode = rng.choice(["I1.4", "I2.8", "I2.11"])
    elif p2 == "P2_006":
        mode = rng.choice([m for m in modes if m != "I1.1"])
    elif f.get("业务数量") == "单业务":
        mode = rng.choice([m for m in modes if m != "I1.2"])
    else:
        mode = rng.choice(modes)
    f["交互模式"] = mode
    f["会话长度"] = derive_session_length(mode)

    if mode == "I1.1":
        p3 = rng.choice([v for v in p3_pool if v not in {"P3_005", "P3_011", "P3_012"}])
    elif mode == "I1.3":
        p3 = rng.choice([v for v in p3_pool if v not in {"P3_002", "P3_003"}])
    else:
        p3 = rng.choice(p3_pool)
    f["P3"] = p3

    if include_outer:
        f["P1"] = rng.choice(approved_values("P1"))
        f["P4"] = rng.choice(approved_values("P4"))
        f["P5"] = rng.choice(approved_values("P5"))
    else:
        f["P1"] = "P1_000"
        f["P4"] = "P4_000"
        f["P5"] = "P5_000"
    return f


def sample_orthogonal_candidate(rng: random.Random, dense: bool = False) -> dict[str, Any]:
    """Generate a single structurally orthogonal candidate across all core layers."""
    blank = rng.random() < 0.15
    f = sample_bundles(rng, blank_history=blank)

    # Sample independent core fields (respecting blank_history initial-state guard)
    core_keys = (
        CORE_INDEPENDENT["故事线"]
        + CORE_INDEPENDENT["场景任务"]
        + ["并列提出需求", "修改需求", "反问", "参照方式"]
    )
    blank_locked = {"初始偏好", "初始个人约定", "初始处理经验", "简称对应对象数"}
    for key in core_keys:
        if key == "历史范围":
            continue
        if blank and key in ("历史回溯距离", "目标时段覆盖", "处理反馈"):
            continue
        if key == "重复关系" and not f["有效重复次数"]:
            continue
        if key == "处理反馈" and f["事件执行状态"] == "仅咨询":
            continue
        if blank and key in blank_locked:
            f[key] = 0 if key == "简称对应对象数" else "无"
            continue
        if dense or rng.random() < 0.45:
            val = rng.choice(approved_values(key))
            if key == "简称对应对象数" and val and f.get("事件证据来源") == "仅单据" and f.get("初始个人约定", "无") == "无":
                val = 0
            f[key] = val

    attach_interaction_and_expression(f, rng, include_outer=True)
    return f


def repair_for_orthogonality(f: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    """Repair perturbed fixture dict so parent-child bundles and derived fields stay structurally orthogonal."""
    out = dict(f)
    # Strip any unapproved review token
    for k in ("P1", "P2", "P3", "P4", "P5"):
        if out.get(k) in REVIEW_TOKENS:
            out[k] = rng.choice(approved_values(k))

    # B1: 周期束
    if out.get("周期粒度", "无固定周期") == "无固定周期":
        for k in ("周期适用日期", "周期内时间浮动", "周期缺失"):
            out.pop(k, None)

    # B2: 干扰束
    if "干扰事件类型" in out or "干扰事件数量" in out:
        if out.get("干扰事件类型", "无") == "无":
            out["干扰事件类型"] = "无"
            out["干扰事件数量"] = 0
        elif not out.get("干扰事件数量", 0):
            out["干扰事件数量"] = rng.choice([1, 2, 3])

    # B3: 变更束
    if out.get("偏好变化方式") in ("逐步迁移", "逐渐弃用"):
        out["变更期限"] = "长期"
    if out.get("偏好变化方式") == "保持":
        out.pop("变更期限", None)
        out.pop("临时变更叠加", None)
    if out.get("临时变更叠加", "无叠加") != "无叠加" and out.get("变更期限") != "限期":
        out["临时变更叠加"] = "无叠加"

    # B4: 多源证据束
    src = out.get("事件证据来源")
    if src in ("仅单据", "仅对话"):
        out.pop("跨源事件关联", None)
        out.pop("多源证据关系", None)
    if src == "仅单据" and out.get("场所识别线索") in ("仅场所名", "两者都有"):
        out["场所识别线索"] = "仅基站"
    if src == "仅对话" and out.get("场所识别线索") in ("仅基站", "两者都有"):
        out["场所识别线索"] = "仅场所名"
    if out.get("跨源事件关联", "同一场次") != "同一场次":
        out.pop("多源证据关系", None)

    # B5: 执行与选择束
    if out.get("事件执行状态") in ("仅咨询", "待执行"):
        out.pop("实际运行结果", None)
        out["有效重复次数"] = 0
    if src == "仅单据" and out.get("事件执行状态") == "仅咨询":
        out["事件执行状态"] = "待执行"
    if out.get("历史范围") == "空白":
        for key in ("历史回溯距离", "目标时段覆盖", "处理反馈", "历史异常"):
            out.pop(key, None)
    if out.get("事件执行状态") in ("仅咨询", "待执行", "未生效即撤销"):
        out.pop("历史异常", None)
    if out.get("事件执行状态") == "仅咨询":
        out.pop("处理反馈", None)
    if not out.get("有效重复次数"):
        out.pop("重复关系", None)
    if out.get("历史异常") == "被动降质":
        out["配置选择方式"] = "被动调整"

    # B6: 业务与范围束
    app = out.get("目标应用")
    if app in RULES["app_catalog"]:
        subs = RULES["app_catalog"][app]["sub_services"]
        if out.get("子业务类型") not in subs and out.get("业务合法性") != "应用与用途不匹配":
            out["子业务类型"] = subs[0]
        elif out.get("子业务类型") in subs and out.get("业务合法性") == "应用与用途不匹配":
            out["业务合法性"] = "白名单内"
        if out.get("业务组合") == "同应用多用途" and len(subs) < 2:
            out["业务组合"] = "多应用同类业务"
    if out.get("业务数量") == "单业务":
        out.pop("业务组合", None)
        if out.get("参数适用范围") in ("多业务共享", "各业务独立"):
            out.pop("参数适用范围", None)
    if out.get("参数适用范围") == "分时段配置":
        out["时间段数量"] = "多时间段"

    # B7: 时间与参数合法性束
    if out.get("时间合法性") == "时长矛盾":
        out["时间要素组合"] = "三项齐全"
    if "参数类型" in out and out.get("目标应用") in RULES["app_catalog"]:
        rule = business_constraints(out, {})
        supported = set(rule["required"] + rule["optional"])
        if METRICS[out["参数类型"]] not in supported:
            out["参数合法性"] = "业务不支持"
        elif out.get("参数合法性") == "业务不支持":
            out["参数合法性"] = "合法"

    # Auto-derived 会话长度
    if "交互模式" in out:
        out["会话长度"] = derive_session_length(out["交互模式"])

    return out
