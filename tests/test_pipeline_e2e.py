"""End-to-end dry-run pipeline, dual-view isolation, dashboard, and code-hygiene tests."""

from __future__ import annotations

import json
import re
from pathlib import Path

from src.pipeline.config import REPO_ROOT
from src.pipeline.runner import run_pipeline


def test_no_print_statements_in_pipeline_code() -> None:
    src_dir = REPO_ROOT / "src" / "pipeline"
    offenders: list[str] = []
    for py_file in src_dir.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        if re.search(r"(?m)^\s*print\(", text):
            offenders.append(str(py_file))
    assert offenders == [], f"Found disallowed print() in: {offenders}"


def test_minimal_20_dry_run_end_to_end(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    dash_root = tmp_path / "lavish"
    res = run_pipeline(
        preset_path="configs/presets/minimal_20.json",
        cli_overrides=[
            f"paths.runs_dir={json.dumps(str(runs_dir))}",
            f"paths.dashboard_root={json.dumps(str(dash_root))}",
        ],
        dry_run=True,
        run_id="test_minimal_20",
    )
    summary = res["summary"]
    assert summary["all_passed"] is True
    assert summary["total_users"] == 20
    assert summary["split_user_counts"] == {"Dev": 4, "Eval": 10, "Held-out": 6}
    assert summary["deterministic_errors"] == 0
    assert summary["reload_isolation_errors"] == 0
    assert summary["dimension_gap_count"] == 0
    assert summary["actual_ratios"]["semi_structured_3gpp_opt1_ratio"] > 0.1
    assert summary["stage_a_semi_structured_ratio"] > 0.1
    assert summary["covered_modes_count"] == 21
    assert summary["total_sessions"] >= 160  # 20 users * 8..12 sessions/user

    run_dir = Path(res["run_dir"])
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "4.0"
    assert (run_dir / "resolved_config.json").exists()
    assert (run_dir / "user_plans.json").exists()
    assert (run_dir / "read_only_env" / "user_packages.json").exists()
    rag_rules = json.loads((run_dir / "read_only_env" / "rag_rules.json").read_text(encoding="utf-8"))
    assert "ticket_quality_judgment_rules" in rag_rules
    for sp in ("Dev", "Eval", "Held-out"):
        ai_path = run_dir / "agent_inputs" / f"{sp}.jsonl"
        assert ai_path.exists()
        assert '"run_status"' not in ai_path.read_text(encoding="utf-8")
        gt_path = run_dir / "eval_ground_truth" / f"{sp}.jsonl"
        assert gt_path.exists()
        for line in gt_path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            assert "memory_blueprint" in row
            assert "subtypes" in row["final_gold_memory_state"]["semantic_memory"]
            assert "evaluation_stream" in row
            stream = row["evaluation_stream"]
            assert any(x["stream_op"] == "write" and x["write_once"] is True for x in stream)
            assert any(x["stream_op"] == "read_only" and x["allow_writeback"] is False for x in stream)
            for c in row["stage_b_eval_cases"]:
                assert c.get("user_simulator_spec") and c["user_simulator_spec"].get("reply_rule")
                g3 = c.get("gold_3gpp_intent")
                if g3:
                    tdate = c["gold_intent_template"].get("target_date")
                    assert tdate
                    items = g3 if isinstance(g3, list) else [g3]
                    for item in items:
                        assert item["execution"]["constraint"]["target_date"] == tdate

    dash = Path(res["dashboard_path"])
    wb = Path(res["workbench_path"])
    idx = Path(res["index_path"])
    assert dash.exists() and "混合记忆数据流水线监控看板" in dash.read_text(encoding="utf-8")
    assert wb.exists() and "resolved_config.json" in wb.read_text(encoding="utf-8")
    assert idx.exists() and "test_minimal_20" in idx.read_text(encoding="utf-8")
