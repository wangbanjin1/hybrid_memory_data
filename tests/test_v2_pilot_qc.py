"""Regression tests for V2 Tables 1-5 dataset pipeline and QC gate."""

from __future__ import annotations

import json
from pathlib import Path

from src.v2.qc_gate import validate_sample

ROOT = Path(__file__).resolve().parents[1]
PILOT_PATH = ROOT / "data" / "processed" / "v2_pilot_3samples.json"


def test_v2_pilot_3samples_pass_qc() -> None:
    assert PILOT_PATH.exists(), "Run scripts/run_v2_pilot_3samples.py first"
    data = json.loads(PILOT_PATH.read_text(encoding="utf-8"))
    assert data["sample_count"] == 3
    for sample in data["samples"]:
        res = validate_sample(sample)
        assert res["passed"], f"QC failed for {sample['persona_id']}: {res['errors']}"
        assert res["ticket_ratio"] >= 0.7
