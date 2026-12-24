"""Independent-expectation tests for counterfactual ground truth and end-to-end reproducibility."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path

from experiments.end_to_end_planning.review_grid import audit
from experiments.end_to_end_planning.verify_hierarchical import combinations as grid
from scripts.run_hierarchical_generation import run_pilot
from src.assessment_plan.factors import read
from src.assessment_plan.hierarchical_planner import plan_hierarchical_sample
from src.assessment_plan.planner import plan
from src.pipeline.memory_state_machine import apply_node_to_memory, init_cold_memory_state

_ACTIVITY_HIGH_FREQ = {"short": 4, "medium": 5, "long": 7}


def _independent_expected_verdict(spec: dict) -> tuple[bool, list[str], bool]:
    """Pure first-principles truth oracle independent of rule_review/audit implementation."""
    story = spec["storyline"]
    activity = spec["profile"]["activity"]
    if story["change_term"] == "保持":
        return True, [], False

    gaps: list[str] = []
    if story["evidence_source"] == "仅单据":
        gaps.append("仅单据无法证明用户明确修改偏好")
    threshold = _ACTIVITY_HIGH_FREQ[activity] if story["period"] == "无固定周期" else 4
    if story["main_repeats"] < threshold:
        gaps.append("变更前缺少有效偏好基线")

    passed = len(gaps) == 0
    return passed, gaps, (not passed)


def _sha256_json(obj: object) -> str:
    payload = json.dumps(obj, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def test_independent_counterfactual_truth_table() -> None:
    """用独立手算真值表逐条核对 144 组反事实判定，并验证反事实回退至保持组严格一致。"""
    specs = list(grid())
    assert len(specs) == 144

    keep_lookup: dict[tuple, dict] = {}
    records: list[tuple[dict, dict]] = []
    for spec in specs:
        rec = audit(spec)
        records.append((spec, rec))
        st = spec["storyline"]
        if st["change_term"] == "保持":
            key = (st["period"], st["main_repeats"], st["has_side_track"], st["evidence_source"])
            keep_lookup[key] = rec

    pass_count = 0
    cf_count = 0
    for spec, rec in records:
        exp_pass, exp_gaps, exp_cf = _independent_expected_verdict(spec)
        assert rec["原目标通过"] is exp_pass, f"{spec['sample_id']} 原目标通过不符"
        assert set(rec["缺口"]) == set(exp_gaps), f"{spec['sample_id']} 缺口集合不符"
        assert ("反事实" in rec["处理"]) is exp_cf, f"{spec['sample_id']} 反事实标记不符"
        if exp_pass:
            pass_count += 1
        if exp_cf:
            cf_count += 1
            st = spec["storyline"]
            keep_key = (st["period"], st["main_repeats"], st["has_side_track"], st["evidence_source"])
            assert keep_key in keep_lookup, f"反事实缺少对应保持基线：{keep_key}"
            keep_rec = keep_lookup[keep_key]
            assert keep_rec["原目标通过"] is True
            assert rec["对照通过"] is True
            assert rec["对照入选"] == keep_rec["对照入选"]

    assert (pass_count, cf_count) == (76, 68)


def test_independent_reproducibility_planner_memory_and_export(tmp_path: Path) -> None:
    """独立验证规划器、记忆状态机与临时目录端到端导出在同输入下 100% 字节级可重复。"""
    # 1. Assessment planner determinism & input immutability
    job = read("assessment_plan/example.json")
    job_snapshot = deepcopy(job)
    r1 = plan(job)
    r2 = plan(job)
    assert job == job_snapshot
    assert _sha256_json(r1) == _sha256_json(r2)

    # 2. Hierarchical sample planner determinism & input immutability
    spec = next(grid())
    spec_snapshot = deepcopy(spec)
    h1 = plan_hierarchical_sample(spec)
    h2 = plan_hierarchical_sample(spec)
    assert spec == spec_snapshot
    assert _sha256_json(h1) == _sha256_json(h2)

    # 3. Memory state machine replay determinism
    seq = [
        {
            "node_id": "rep_1",
            "timestamp": "2026-03-01 20:00:00",
            "carrier": "ticket",
            "role": "silent_ticket",
            "app": "youku_vod",
            "sub_service": "视频",
            "scope": "晚间固定娱乐",
            "kpi": {"resolution": 1080, "rtt_ms": 40},
            "cell_id": "460001A",
        },
        {
            "node_id": "rep_2",
            "timestamp": "2026-03-02 20:00:00",
            "carrier": "dialogue",
            "role": "alias_dialogue",
            "app": "youku_vod",
            "sub_service": "视频",
            "scope": "晚间固定娱乐",
            "venue": "家里客厅",
            "private_alias": "小优",
            "kpi": {"resolution": 1080, "rtt_ms": 40},
        },
    ]
    st1, log1 = init_cold_memory_state(), []
    st2, log2 = init_cold_memory_state(), []
    for ev in seq:
        st1, e1 = apply_node_to_memory(st1, deepcopy(ev))
        st2, e2 = apply_node_to_memory(st2, deepcopy(ev))
        log1.extend(e1)
        log2.extend(e2)
    assert _sha256_json(st1) == _sha256_json(st2)
    assert _sha256_json(log1) == _sha256_json(log2)

    # 4. Pilot export determinism in isolated temporary directories
    dir_a = tmp_path / "repro_a"
    dir_b = tmp_path / "repro_b"
    m_a = run_pilot(dir_a, use_llm=False)
    m_b = run_pilot(dir_b, use_llm=False)
    assert m_a["hashes"] == m_b["hashes"]
    jsonl_files = sorted(p.name for p in dir_a.glob("*.jsonl"))
    assert jsonl_files, "Expected exported .jsonl files from run_pilot"
    for fname in jsonl_files:
        ha = hashlib.sha256((dir_a / fname).read_bytes()).hexdigest()
        hb = hashlib.sha256((dir_b / fname).read_bytes()).hexdigest()
        assert ha == hb, f"导出文件 {fname} 字节级不可重复"
