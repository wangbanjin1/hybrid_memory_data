"""Regression tests for globally unique ticket record_ids across code and stored batches."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.migrate_ticket_record_ids import RUNS_DIR, audit_global_uniqueness
from src.pipeline.rolling_qc import run_gate1_deterministic


def test_all_batches_have_globally_unique_scoped_record_ids():
    total, unique, dups = audit_global_uniqueness()
    assert total > 0
    assert total == unique
    assert dups == []


def test_agent_inputs_and_eval_gt_record_ids_match():
    for bdir in sorted(RUNS_DIR.glob("batch_*")):
        if not bdir.is_dir():
            continue
        gt_dir = bdir / "eval_ground_truth"
        ag_dir = bdir / "agent_inputs"
        if not gt_dir.is_dir() or not ag_dir.is_dir():
            continue
        for gt_file in sorted(gt_dir.glob("*.jsonl")):
            ag_file = ag_dir / gt_file.name
            if not ag_file.is_file():
                continue
            gt_rows = [json.loads(l) for l in gt_file.read_text(encoding="utf-8").splitlines() if l.strip()]
            ag_rows = [json.loads(l) for l in ag_file.read_text(encoding="utf-8").splitlines() if l.strip()]
            assert len(gt_rows) == len(ag_rows)
            for g, a in zip(gt_rows, ag_rows, strict=True):
                g_ids = [
                    (e.get("ticket_payload") or {}).get("record_id")
                    for e in g.get("stage_a_events", [])
                    if e.get("carrier") == "ticket"
                ]
                a_ids = [
                    (e.get("ticket_payload") or {}).get("record_id")
                    for e in a.get("stage_a_events", [])
                    if e.get("carrier") == "ticket"
                ]
                assert len(g_ids) == len(a_ids)
                assert set(g_ids) == set(a_ids)


def test_gate1_rejects_duplicate_and_unscoped_record_ids():
    row_dup = {
        "persona_id": "U001",
        "stage_a_events": [
            {
                "node_id": "U001_n01",
                "timestamp": "2026-01-01 10:00:00",
                "carrier": "ticket",
                "ticket_payload": {"record_id": "EXP_U001_20260101100000_01"},
            },
            {
                "node_id": "U001_n02",
                "timestamp": "2026-01-02 10:00:00",
                "carrier": "ticket",
                "ticket_payload": {"record_id": "EXP_U001_20260101100000_01"},
            },
        ],
        "stage_b_eval_cases": [],
    }
    res_dup = run_gate1_deterministic([row_dup])
    assert any("DUPLICATE_TICKET_RECORD_ID" in err for err in res_dup["errors"])

    row_unscoped = {
        "persona_id": "U002",
        "stage_a_events": [
            {
                "node_id": "U002_n01",
                "timestamp": "2026-01-01 10:00:00",
                "carrier": "ticket",
                "ticket_payload": {"record_id": "EXP2026010110000001"},
            }
        ],
        "stage_b_eval_cases": [],
    }
    res_unscoped = run_gate1_deterministic([row_unscoped])
    assert any("TICKET_RECORD_ID_NOT_SCOPED" in err for err in res_unscoped["errors"])
