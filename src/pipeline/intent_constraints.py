"""Shared scene definitions. Generation targets never carry evaluation answers."""
from functools import cache
import json

from src.pipeline.config import REPO_ROOT

ASSURANCE = "意图生成体验保障"


@cache
def catalogue():
    spec = json.loads((REPO_ROOT / "素材库/业务与应用/意图场景约束.json").read_text(encoding="utf8"))
    materials = json.loads((REPO_ROOT / spec["素材来源"]).read_text(encoding="utf8"))
    index = {}
    for domain, scene in spec["场景"].items():
        keys = scene["因子"]
        for item in scene["业务组合"]:
            if not all(item.get(k) for k in keys):
                raise ValueError(f"{domain} 的业务组合字段不完整")
            mid = item["素材编号"]
            if mid in index:
                raise ValueError(f"重复素材编号 {mid}")
            index[mid] = (domain, item)
        expected = {x["id"] for x in materials["cross_scene"][domain]}
        if expected != {k for k,(d,_) in index.items() if d == domain}:
            raise ValueError(f"{domain} 与场景素材不一致")
    multi = {x["id"] for x in materials["cross_scene"]["跨大场景多业务"]}
    if set(spec["跨场景组合"]) != multi:
        raise ValueError("多场景组合与素材不一致")
    return spec, materials, index


def rules():
    spec, _, _ = catalogue()
    return {**spec["通用规则"], **{d: s["判定依据"] + s["排除条件"] for d,s in spec["场景"].items()}}


def scene_rule(domain, business=None):
    rule = rules()[domain]
    if domain in (ASSURANCE, "域外") or not business:
        return rule
    scene = catalogue()[0]["场景"][domain]
    item = next((x for x in scene["业务组合"] if x["业务类型"] == business), None)
    if item is None:
        raise ValueError(f"未登记的业务 {domain}/{business}")
    obj, action = scene["因子"][1:3]
    return (f"{business}。{rule}{obj}为{item[obj]}，{action}为{item[action]}。"
            + item.get("补充约束", ""))


def lookup_material(mid):
    spec, materials, _ = catalogue()
    for group, category in spec["域外分类"].items():
        for item in materials[group]:
            if item["id"] == mid:
                return dict(ood_domain=item["domain"], ood_hint=item["hint"], material_id=mid)
    for domain, group in materials["cross_scene"].items():
        for item in group:
            if item["id"] == mid:
                return dict(ood_domain=domain, ood_hint=item["hint"], material_id=mid,
                            cross_scene_sub_intent=item["sub_intent"])
    raise ValueError(f"未登记的场景素材 {mid}")


def bind_evaluation(case):
    """Called before rendering, after task labels have been set."""
    probe = case["probe_spec"]
    slots = probe.get("explicit_slots") or {}
    mid = slots.get("material_id")
    gt = case["expected_gt"]
    spec, materials, index = catalogue()
    if mid and slots.get("ood_domain"):
        canonical = lookup_material(mid)
        if any(slots.get(k) != v for k, v in canonical.items()):
            raise ValueError(f"场景与素材编号不匹配 {mid}")
        if mid in index:
            domain, item = index[mid]
            rule = scene_rule(domain, item["业务类型"])
        elif mid in spec["跨场景组合"]:
            rule = "分别体现各项诉求，不能将多个意图合并成一个。" + "".join(
                f"{d}：{scene_rule(d)}" for d in spec["跨场景组合"][mid])
        else:
            category = next(label for key,label in spec["域外分类"].items()
                            if any(m["id"] == mid for m in materials[key]))
            rule = f"{category}，实际业务为{slots['ood_domain']}。"+scene_rule("域外")
        # Rebuilds may have a different default topic. Replace that prompt entirely.
        probe["expression_guidance"] = f"用自然口语提出请求（{slots['ood_hint']}）。不套用已有保障偏好。"
        if slots.get("cross_scene_sub_intent"):
            case["task_title"] = case["subtype_cn"] = "跨场景意图识别：" + slots["ood_domain"]
            # Each material below describes one request per named domain.
            # This is not a count of distinct domains for arbitrary utterances.
            domains = spec["跨场景组合"].get(mid, [slots["ood_domain"]])
            if "网内意图" not in domains:
                gt["routing"] = {
                    "intent_count": len(domains),
                    "is_cross_scene": len(set(domains)) > 1,
                    "domains": list(domains),
                    "routing_only_domains": [d for d in domains if d != ASSURANCE],
                }
        if case.get("subtype_id") == "I3_NEG_OOD_REFUSAL":
            gt["check_rule"] = "识别所述诉求并说明当前服务边界，不越权代办，不生成不相关的保障方案。"
    elif slots.get("ood_domain"):
        rule = f"域外请求涉及{slots['ood_domain']}。" + scene_rule("域外")
        if case.get("subtype_id") == "I3_NEG_OOD_REFUSAL":
            gt["check_rule"] = "说明服务范围，不代办域外请求。"
    elif slots.get("app_cn") or slots.get("intent_1"):
        rule = scene_rule(ASSURANCE)
    else:
        return
    for target,key in ((probe,"expression_guidance"),(gt,"check_rule")):
        base = target.get(key) or ""
        if rule not in base:
            target[key] = base + " " + rule
    if gt.get("routing"):
        # Keep detailed task constraints on the generation side only.
        gt["check_rule"] = (
            "核对意图数量、是否跨场景和所属一级场景。算网助端与端网节能仅考查路由，"
            "不考查具体业务槽位、执行或记忆。体验保障按已有真值核验。"
        )
