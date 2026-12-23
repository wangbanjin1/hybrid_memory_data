"""Re-run deterministic combinations and a two-batch coverage check in a temporary ledger."""

import copy
import csv
import itertools
import json
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from pathlib import Path

if __package__:
    from .run_hierarchical_demo import EXP_DIR, FLAGSHIP_SPEC, plan_hierarchical_sample
else:
    from run_hierarchical_demo import EXP_DIR, FLAGSHIP_SPEC, plan_hierarchical_sample

from src.assessment_plan.hierarchical_batch import reserve, review


def combinations():
    for i, (period, n, side, term, source) in enumerate(
        itertools.product(
            ["日", "周", "月", "无固定周期"],
            [1, 4, 5],
            [False, True],
            ["保持", "限期", "长期"],
            ["仅单据", "对话与单据"],
        ),
        1,
    ):
        spec = copy.deepcopy(FLAGSHIP_SPEC)
        spec["sample_id"] = f"grid-{i}"
        spec["storyline"].update(
            period=period,
            main_repeats=n,
            has_side_track=side,
            change_mode="保持" if term == "保持" else "明确修改",
            change_term=term,
            evidence_source=source,
            span_days=200,
        )
        spec["capacity"]["days"] = 200
        if not side:
            spec["candidate_request_slots"] = [
                s for s in spec["candidate_request_slots"] if s["slot_kind"] != "reuse_side"
            ]
        yield spec


def main():
    summary = Counter()
    tasks = set()
    auto_tasks = set()
    specs = []
    with (EXP_DIR / "分层组合验证.csv").open("w", encoding="utf-8-sig", newline="") as out:
        rows = csv.writer(out)
        rows.writerow(
            [
                "编号",
                "周期",
                "次数",
                "支线",
                "变更",
                "来源",
                "结果",
                "实排事件",
                "依赖缺额",
                "独立缺额",
                "任务",
                "原因",
                "自动候选依赖缺额",
                "自动候选独立缺额",
                "自动候选入选任务",
            ]
        )
        for spec in combinations():
            s = spec["storyline"]
            a = plan_hierarchical_sample(spec)
            val = a["validation"]
            expected = s["change_term"] == "保持" or (
                s["evidence_source"] != "仅单据"
                and s["main_repeats"] >= (5 if s["period"] == "无固定周期" else 4)
            )
            assert expected == val["passed"], (s, val)
            label = "通过" if expected else "预检拒绝"
            summary[label] += 1
            selection = a.get("stage3_matching_selection", {})
            ids = selection.get("selected_ids", [])
            tasks.update(ids)
            auto = {k: v for k, v in spec.items() if k != "candidate_request_slots"}
            other = plan_hierarchical_sample(auto)
            assert other["validation"]["passed"] == expected
            gaps = other["validation"].get("shortage", {})
            auto_ids = other.get("stage3_matching_selection", {}).get("selected_ids", [])
            auto_tasks.update(auto_ids)
            if expected:
                assert selection["budget_ledger"]["planned_events"] == val["actual_history_events"]
                if not any(gaps.values()):
                    specs.append(auto)
                summary["自动候选足额" if not any(gaps.values()) else "自动候选有缺额"] += 1
                summary["请求足额" if not any(val["shortage"].values()) else "请求有缺额"] += 1
            rows.writerow(
                [
                    spec["sample_id"],
                    s["period"],
                    s["main_repeats"],
                    s["has_side_track"],
                    s["change_term"],
                    s["evidence_source"],
                    label,
                    val.get("actual_history_events"),
                    val.get("shortage", {}).get("依赖"),
                    val.get("shortage", {}).get("独立"),
                    " | ".join(ids),
                    " | ".join(val["errors"]),
                    gaps.get("依赖"),
                    gaps.get("独立"),
                    " | ".join(auto_ids),
                ]
            )
    with tempfile.TemporaryDirectory() as tmp:
        keys = set()
        for _ in range(2):
            with closing(sqlite3.connect(Path(tmp) / "verify.db")) as db:
                run = reserve(db, specs, 10)
                assert not run["shortage"] and not keys.intersection(run["reserved"])
                keys.update(run["reserved"])
                for k in run["reserved"]:
                    review(db, k, "accepted")
    (EXP_DIR / "分层验证汇总.json").write_text(
        json.dumps(
            {
                **summary,
                "固定候选任务": sorted(tasks),
                "自动候选任务": sorted(auto_tasks),
                "重启两批不同组合": len(keys),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )
    (EXP_DIR / "分层输入示例.jsonl").write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in [FLAGSHIP_SPEC, *specs[:4]]) + "\n",
        encoding="utf8",
    )


if __name__ == "__main__":
    main()
