"""对高频习惯请求按其实际引用的历史单据复算，不从整包标签推断用户授权。"""

from collections import Counter
from datetime import datetime

from src.assessment_plan.evidence_paths import REP, canonical

HABIT = "M1_POS_FREQ_HABIT"


def audit_habit(row, case):
    events = {e["node_id"]: e for e in row["stage_a_events"]}
    target = case["gold_intent_template"]
    venue = case["probe_spec"]["explicit_slots"].get("venue")
    locations = row["profile"].get("location_mapping_hidden") or {}
    threshold = row["sample_factor_card"]["frequency_bands"]["high_freq_fastpath"][0]
    cutoff = datetime.fromisoformat(case["query_timestamp"])
    ids = case["gold_evidence_node_ids"]
    forbidden = set(case.get("forbidden_evidence_node_ids", []))
    errors = set()
    if len(ids) != len(set(ids)):
        errors.add("重复引用")
    groups = Counter()
    seen = set()
    for key in set(ids):
        e = events.get(key)
        if not e or key in forbidden:
            errors.add("非法引用")
            continue
        if e.get("carrier") != "ticket":
            errors.add("非单据")
            continue
        if not all(
            e.get(k) and datetime.fromisoformat(e[k]) <= cutoff for k in ("ended_at", "uploaded_at")
        ):
            errors.add("未结束或未上传")
            continue
        if (
            e["app"] != target["app"]
            or e["sub_service"] != target["sub_service"]
            or not e["kpi"]
            or e["kpi"] != target["kqi"]
        ):
            errors.add("目标业务或参数不符")
            continue
        if e.get("passive_degradation") or e.get("run_status") != "smooth":
            errors.add("待复核运行质量")
            continue
        rid = e["ticket_payload"]["record_id"]
        if not rid or rid in seen:
            errors.add("单据标识重复或缺失")
            continue
        seen.add(rid)
        groups[(e["cell_id"], e["scope"])] += 1
    count = max(groups.values(), default=0)
    location = "缺少映射"
    if len(groups) > 1:
        location = "多范围待消歧"
    elif groups and venue:
        cell, _ = next(iter(groups))
        if cell in locations:
            location = "映射一致" if locations[cell] == venue else "映射冲突"
            if location == "映射冲突":
                errors.add(location)
    if case["prior_occurrence_count"] != len(set(ids)):
        errors.add("历史次数不符")
    tiers = {
        p[len(REP) + 3 :].split(" / ")[0]
        for p in canonical(row["factor_paths"])
        if p.startswith(REP + " / ")
    }
    actual = (
        "稳定高频"
        if count > threshold
        else "刚达门槛"
        if count == threshold
        else "偶发未达门槛"
        if count
        else "零次"
    )
    return dict(
        历史次数=case["prior_occurrence_count"],
        引用节点=len(set(ids)),
        目标同组单据=count,
        高频门槛=threshold,
        包级档位="、".join(sorted(tiers)) or "未记录",
        按单据复算=actual,
        场所核查=location,
        自主选择="缺逐单来源，待核",
        检查提示=sorted(errors),
    )
