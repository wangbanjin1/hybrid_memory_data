"""Static factor catalogue and a small full-factorial experiment for the offline view."""

import copy
import hashlib
import json
from itertools import product
from pathlib import Path

from src.assessment_plan.hierarchical_planner import plan_hierarchical_sample

ROOT = Path(__file__).resolve().parents[2]


def catalogue():
    raw = json.loads((ROOT / "因子树/因子树.json").read_text(encoding="utf-8-sig"))

    def project(node):
        # Only expose active factors. The original tree also holds audit and derived fields.
        if node["条件"] == "固定为空，不参与组合" or node.get("角色") or node.get("状态") == "待审核":
            return None
        children = [v for child in node["子项"] if (v := project(child))]
        if node["子项"] and not children:
            return None
        return dict(
            name=node["名称"],
            kind=node["类型"],
            min=min(node["下限"],len(children)),
            max=min(node["上限"],len(children)),
            why=node.get("依据", ""),
            condition=node.get("条件", ""),
            status=node.get("状态", ""),
            children=children,
        )

    return [project(d) for d in raw["维度"]]


def experiment(spec, sample, *, expanded=False, vary_side=False):
    """Vary one factor per dimension. Keep the two main-line slots in the same context."""
    if not spec:
        return []
    base = spec["storyline"]["main_repeats"]
    app = spec["tracks"]["main_app"]
    slots = {s["slot_kind"]: s["slot_no"] for s in sample["stage2_candidate_slots"]}
    out = []
    for n, application, kind, expr, term, period, side in product(
        (3, 4, 5),
        ("tencentmeeting", "weixin"),
        ("reuse_main", "override_main"),
        ("P3_005", "P3_003"),
        ("保持", "限期", "长期") if expanded else ("限期",),
        ("日", "周", "月") if expanded else ("周",),
        ("douyin", "baidu_netdisk") if vary_side else (spec["tracks"]["side_app"],),
    ):
        case = copy.deepcopy(spec)
        case["storyline"]["main_repeats"] = n
        if expanded:
            case["storyline"].update(period=period, change_mode="保持" if term == "保持" else "明确修改",
                                     change_term="" if term == "保持" else term)
            if period == "月":
                case["capacity"]["days"] = case["storyline"]["span_days"] = 180
        case["tracks"]["main_app"] = application
        case["tracks"]["side_app"] = side
        if side == "baidu_netdisk":
            case["tracks"]["side_venue"] = "居家书房"
        slot = slots[kind]
        case["candidate_request_slots"][slot - 1]["expression"] = {"P3": expr}
        result = plan_hierarchical_sample(case)
        valid = result["validation"]["passed"]
        selection = result.get("stage3_matching_selection", {})
        matched = next((m for m in selection.get("slot_matches", []) if m["slot_no"] == slot), {})
        chosen = next((d for d in selection.get("decisions", []) if d["slot_no"] == slot), None)
        observed = sample["stage2_candidate_slots"]
        current = (
            period == "周" and term == "限期" and n == base and side == spec["tracks"]["side_app"]
            and application == app
            and any(s["slot_no"] == slot and s["feature_dict"]["P3"] == expr for s in observed)
        )
        if current and result != sample:
            raise ValueError("组合示例与当前样本不一致")
        reasons = list(result["validation"]["errors"])
        if not valid and "变更前缺少有效偏好基线" in reasons:
            threshold = sample["stage1_storyline"]["达标门槛"]["周期偏好门槛C"]
            reasons = [f"主线重复 {n} 次，形成周期偏好需要 {threshold} 次。当前没有可修改的偏好。"
                       if x == "变更前缺少有效偏好基线" else x for x in reasons]
        if valid and not chosen:
            if n < sample["stage1_storyline"]["达标门槛"]["周期偏好门槛C"]:
                reasons.append("主线尚未形成周期偏好，不能复用或覆盖。其他业务线仍可参与评测。")
            if (kind == "reuse_main") != (expr == "P3_005"):
                reasons.append(
                    "本例的历史复用要求从历史补参，显式覆盖要求用户说出新配置。当前信息呈现方式与该请求的任务要求不符。"
                )
            if (
                kind == "override_main"
                and sample["stage1_storyline"]["达标门槛"]["周期偏好门槛C"] <= n < sample["stage1_storyline"]["达标门槛"]["稳定高频门槛H"]
            ):
                reasons.append(
                    "本例显式覆盖任务要求先有稳定高频偏好。4 次能形成周期规律，尚未达到 5 次的高频门槛。"
                )
            reasons.extend(
                x["reason"] for x in selection.get("rejected", []) if x["slot_no"] == slot
            )
        trace = None
        if valid and not expanded:
            actions = {t["seq"]: t for t in result["stage4_memory_truth"]["transitions"]}
            requests = result["eval_samples"]
            target = next((r for r in requests["independent_requests"] + requests["cross_session_requests"]
                           if r["slot_no"] == slot), None)
            trace = {
                "events": [
                    {**{k: e[k] for k in ("seq", "time_label", "track_role", "target_biz", "summary")},
                     "action": actions[e["seq"]]["action"], "delta": actions[e["seq"]]["delta_desc"]}
                    for e in result["stage4_history_events"]
                ],
                "interaction": target["interaction"] if target else None,
            }
        out.append(
            dict(
                values=[
                    str(n) + " 次",
                    {"tencentmeeting": "腾讯会议", "weixin": "微信视频通话"}[application],
                    "复用历史" if kind == "reuse_main" else "直接指定",
                    "按老习惯" if expr == "P3_005" else "说清新配置",
                ],
                valid=valid, trace=trace,
                current=current,
                slot=slot,
                feasible=matched.get("feasible_ids", []),
                decision=chosen,
                reasons=reasons,
            )
        )
        if expanded:
            row = out[-1]
            row["values"].extend([term, period])
            if vary_side:
                row["values"].append("抖音直播" if side == "douyin" else "百度网盘")
            row["plan"] = result if valid else None
            row["digest"] = hashlib.sha256(json.dumps(result, ensure_ascii=False, sort_keys=True).encode()).hexdigest() if valid else ""
    return out
