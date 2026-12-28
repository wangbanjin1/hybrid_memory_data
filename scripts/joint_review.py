"""只读回放四批数据，导出逐请求及逐任务的结构、证据可见性检查。"""

import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from scripts import phase_audit
from src.assessment_plan.evidence_paths import KNOWN, canonical, inspect_conditions

OUT = phase_audit.OUT / "联合审核"


def visibility(case, events):
    wanted = set(case["gold_evidence_node_ids"])
    banned = set(case["forbidden_evidence_node_ids"])
    if wanted & banned:
        return "必需与禁用重叠"
    if (wanted | banned) - events.keys():
        return "引用不存在"
    if not wanted:
        return "未列必需证据"
    cutoff = datetime.fromisoformat(case["query_timestamp"])
    for key in wanted:
        event = events[key]
        stamp = event.get("uploaded_at") or event.get("timestamp")
        if not stamp or datetime.fromisoformat(stamp) > cutoff:
            return "时点不可用"
    return "引用已可见"


def frequency(case, events, card):
    """按请求引用的实际单据去重。静默单据缺用户选择来源，不据此判定已形成偏好。"""
    if case["task_id"] != "M1_POS_FREQ_HABIT":
        return ["", "", ""]
    threshold = card["frequency_bands"]["high_freq_fastpath"][0]
    groups = {}
    for key in set(case["gold_evidence_node_ids"]):
        event = events.get(key)
        if not event or event["carrier"] != "ticket" or event["passive_degradation"]:
            continue
        if event["run_status"] != "smooth" or not event["kpi"]:
            continue
        if (
            not event.get("uploaded_at")
            or max(event["uploaded_at"], event["ended_at"]) > case["query_timestamp"]
        ):
            continue
        scope = (
            event["app"],
            event["sub_service"],
            event["scope"],
            json.dumps(event["kpi"], sort_keys=True),
        )
        groups.setdefault(scope, set()).add(event["ticket_payload"]["record_id"])
    count = max(map(len, groups.values()), default=0)
    return [
        threshold,
        count,
        "数量达标，自主选择待证" if count >= threshold else "同范围同配置单据不足",
    ]


def rows():
    tasks = phase_audit.read("configs/assessment_plan/tasks.json")
    tree = phase_audit.read("因子树/因子树.json")
    checks = {x["任务标识"]: x for x in tree["任务审核"]}
    assert checks.keys() == tasks.keys()
    for k, t in tasks.items():
        assert t["检查路径"] == checks[k]["路径"] and set(t["检查路径"]) <= KNOWN
    requests = [
        [
            "批次",
            "包序号",
            "请求序号",
            "包类型",
            "评测任务",
            "路径命中",
            "必要结构检查",
            "缺失或不符条件",
            "证据引用",
            "必需证据条数",
            "高频门槛",
            "同组单据数",
            "高频单据复核",
        ]
    ]
    n, valid = Counter(), Counter()
    reasons = {k: Counter() for k in tasks}
    for f in sorted(Path("runs/archived").glob("batch_0[4-7]*/eval_ground_truth/Eval.jsonl")):
        with f.open(encoding="utf-8-sig") as stream:
            for number, line in enumerate(stream, 1):
                pack = json.loads(line)
                p = canonical(pack["factor_paths"])
                assert set(p) <= KNOWN
                events = {e["node_id"]: e for e in pack["stage_a_events"]}
                assert len(events) == len(pack["stage_a_events"])
                for i, c in enumerate(pack["stage_b_eval_cases"], 1):
                    key = c["task_id"]
                    t = tasks[key]
                    hits, gaps = inspect_conditions(t, p)
                    requests.append(
                        [
                            f.parents[1].name[6:8],
                            number,
                            i,
                            "占位" if pack["is_placeholder"] else "常规",
                            checks[key]["任务"],
                            "有" if hits else "无",
                            "待核" if gaps else "候选",
                            "、".join(gaps),
                            visibility(c, events),
                            len(c["gold_evidence_node_ids"]),
                            *frequency(c, events, pack["sample_factor_card"]),
                        ]
                    )
                    n[key] += 1
                    valid[key] += int(not gaps)
                    reasons[key].update(gaps)
    summary = [
        [
            "评测任务",
            "原始必要条件",
            "应核对的证据",
            "判定要求",
            "直接请求",
            "结构候选",
            "待核",
            "缺口及出现次数（可重叠）",
            "当前检查路径",
        ]
    ]
    for k, t in tasks.items():
        x = checks[k]
        summary.append(
            [
                x["任务"],
                x["条件"],
                x["证据"],
                x["核对"],
                n[k],
                valid[k],
                n[k] - valid[k],
                "、".join(f"{r} {v}" for r, v in reasons[k].most_common()),
                "；".join(t["检查路径"]),
            ]
        )
    return summary, requests


def main():
    OUT.mkdir(exist_ok=True)
    tables = dict(zip(("任务证据核对", "逐请求复算"), rows(), strict=True))
    for name, data in tables.items():
        with (OUT / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as stream:
            csv.writer(stream).writerows(data)
    if (OUT / "门禁基线.json").exists():
        previous = phase_audit.OUT
        try:
            phase_audit.OUT = OUT
            phase_audit.build()
            phase_audit.save("联合底表.json", tables | phase_audit.read(OUT / "审核底表.json"))
        finally:
            phase_audit.OUT = previous


if __name__ == "__main__":
    main()
