"""Stage 6 automated gate: verify consolidated review bundle, HTML overview, and gate ledger."""

from __future__ import annotations

from pathlib import Path

from scripts.run_stage6_review import run_stage6_review


def test_stage6_review_bundle_deterministic_without_sub_pytest(tmp_path: Path):
    r1 = run_stage6_review(tmp_path / "r1", run_gates=False)
    r2 = run_stage6_review(tmp_path / "r2", run_gates=False)
    assert r1["hashes"] == r2["hashes"]
    assert (tmp_path / "r1" / "总览与评审验收报告.md").exists()
    assert (tmp_path / "r1" / "动态评测重构全景看板.html").exists()
    assert (tmp_path / "r1" / "门禁验收总表.csv").exists()
    html = (tmp_path / "r1" / "动态评测重构全景看板.html").read_text(encoding="utf-8")
    assert "65 项任务五层分账" in html
    assert "原有基线门禁与新增重构门禁分开列账" in html
    assert "双轨" not in html
