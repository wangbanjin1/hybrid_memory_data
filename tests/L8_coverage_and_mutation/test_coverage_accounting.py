"""L8 Coverage & Accounting contracts: grid projections, ledger split, coverage credit, review transitions, and counterfactual dedup."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from copy import deepcopy
from itertools import combinations, product
from pathlib import Path

import pytest

from experiments.end_to_end_planning.review_grid import audit
from experiments.end_to_end_planning.verify_hierarchical import combinations as grid
from src.assessment_plan.factors import TASKS
from src.assessment_plan.hierarchical_batch import review
from src.assessment_plan.planner import credited
from src.assessment_plan.rule_review import evidence_gaps, facts

ROOT = Path(__file__).resolve().parents[2]
AXES = {
    "主线周期": ["日", "周", "月", "无固定周期"],
    "自主执行次数": [1, 4, 5],
    "含独立支线": [False, True],
    "期限": ["不适用", "限期", "长期"],
    "来源": ["仅单据", "对话与单据"],
}


def cases(rows):
    return pytest.mark.parametrize("case", [
        pytest.param(row, id=str(i)) for i, row in enumerate(rows, 1)
    ])


@pytest.fixture(scope="module")
def records():
    return [audit(spec) for spec in grid()]


@cases([keys for n in (1, 2, 3, 5) for keys in combinations(AXES, n)])
def test_projection(case, records):
    expected = set(product(*(AXES[k] for k in case)))
    observed = {tuple(row["条件"][k] for k in case) for row in records}
    assert len(records) == 144
    assert observed == expected, f"缺失{expected - observed}，额外{observed - expected}"


@cases(["通过齐额", "通过缺额", "拒绝对照齐额", "拒绝对照缺额", "原目标任务", "审查明细", "证据缺口"])
def test_ledger(case, records):
    assert len({r["编号"] for r in records}) == len(records) == 144
    if case == "审查明细":
        path = ROOT / "experiments/end_to_end_planning/规则审查明细.json"
        saved = json.loads(path.read_text(encoding="utf8"))
        assert saved["明细"] == records
        assert saved["统计"] == {"总数": 144, "原目标通过": 76, "反事实可选题": 68, "状态": {"待盲审": 144}}
    elif case == "原目标任务":
        titles = {t["title"] for t in TASKS.values()}
        hits = {x for r in records if r["原目标通过"] for x in r["对照入选"]}
        assert hits <= titles and len(hits) == 15 and len(titles - hits) == 50
    elif case == "证据缺口":
        reasons = Counter(tuple(r["缺口"]) for r in records if not r["原目标通过"])
        a, b = "仅单据无法证明用户明确修改偏好", "变更前缺少有效偏好基线"
        assert reasons == {(a,): 28, (b,): 20, (a, b): 20}
    else:
        counts = Counter((r["原目标通过"], r["请求缺额"]) for r in records)
        key, count = {
            "通过齐额": ((True, 0), 70),
            "通过缺额": ((True, 1), 6),
            "拒绝对照齐额": ((False, 0), 56),
            "拒绝对照缺额": ((False, 1), 12),
        }[case]
        assert counts[key] == count


@cases(["空批次", "单任务", "同任务不同组合", "不同任务同组合", "重复观测", "分批合并"])
def test_credit(case):
    first, second = list(TASKS)[:2]
    a = {"id": first, "combo": "场景甲"}
    b = dict(a, combo="场景乙")
    c = dict(a, id=second)
    decisions = {
        "空批次": [],
        "单任务": [a],
        "同任务不同组合": [a, b],
        "不同任务同组合": [a, c],
        "重复观测": [a, a],
        "分批合并": [a, b, c, c],
    }[case]
    base = credited({}, decisions[:1])
    before = deepcopy(base)
    total = credited(base, decisions[1:])
    assert before == base
    assert total == credited({}, decisions)
    assert total["tasks"] == Counter(x["id"] for x in decisions)
    assert total["pairs"] == Counter(f"{x['id']}@{x['combo']}" for x in decisions)


@cases(product(["pending", "accepted", "rejected"], ["accepted", "rejected", "pending"]))
def test_review_transition(case):
    source, target = case
    db = sqlite3.connect(":memory:")
    try:
        db.execute("CREATE TABLE hierarchical_plans(fingerprint TEXT PRIMARY KEY,state TEXT)")
        db.execute("INSERT INTO hierarchical_plans VALUES ('x',?)", (source,))
        db.commit()
        allowed = source == "pending" and target != "pending"
        if allowed:
            review(db, "x", target)
        else:
            with pytest.raises(ValueError):
                review(db, "x", target)
        assert db.execute("SELECT state FROM hierarchical_plans").fetchone()[0] == (
            target if allowed else source
        )
    finally:
        db.close()


def test_counterfactuals_add_no_new_conditions():
    unchanged, rejected = set(), []
    for spec in grid():
        s = spec["storyline"]
        key = (s["period"], s["main_repeats"], s["has_side_track"], s["evidence_source"])
        if s["change_term"] == "保持":
            unchanged.add(key)
        elif evidence_gaps(facts(spec)):
            rejected.append(key)
    assert len(rejected) == 68
    assert len(set(rejected)) == 34
    assert set(rejected) <= unchanged
