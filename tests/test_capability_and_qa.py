"""Unit and integration tests for capability_plan DAG, independent multi-intent, and QA workbench."""

from __future__ import annotations

import json
import re
from pathlib import Path

from src.pipeline.capability_plan import build_capability_plan_from_gold, validate_capability_plan
from src.pipeline.config import load_config
from src.pipeline.qa_auditor import (
    audit_memory_blueprint_lineage,
    audit_stage_a_carrier_cooperation,
    audit_stage_b_case,
    compute_mos_breakdown,
)
from src.pipeline.rule_engine import BusinessRuleEngine
from src.pipeline.runner import run_pipeline


def test_capability_plan_builders_and_validation() -> None:
    cfg = load_config()
    cap_reg = cfg["capability_registry"]

    # 1. None -> None (no execution)
    assert build_capability_plan_from_gold(None) is None
    assert validate_capability_plan(None, cap_reg) == []

    # 2. Single intent
    p_single = build_capability_plan_from_gold(
        {
            "app": "腾讯会议",
            "sub_service": "视频会议",
            "business_id": "meeting",
            "target_date": "2026-03-20",
            "start_time": "10:00",
            "end_time": "11:00",
            "duration_min": 60,
            "venue": "办公室",
            "kqi": {"resolution": 1080, "rtt_ms": 50},
        }
    )
    assert p_single is not None
    assert p_single["plan_type"] == "single_capability"
    assert len(p_single["steps"]) == 1
    assert validate_capability_plan(p_single, cap_reg) == []

    # 3. Concurrent parallel multi-intent
    p_par = build_capability_plan_from_gold(
        {
            "target_date": "2026-03-20",
            "start_time": "20:00",
            "end_time": "21:00",
            "duration_min": 60,
            "venue": "家里书房",
            "multi_intent_relation": "concurrent_parallel",
            "multi_intents": [
                {"app": "腾讯会议", "sub_service": "视频会议", "business_id": "meeting", "kqi": {"resolution": 1080, "rtt_ms": 50}},
                {"app": "百度网盘", "sub_service": "大文件下载", "business_id": "download", "kqi": {"bitrate_kbps": 30000}},
            ],
        }
    )
    assert p_par is not None
    assert p_par["plan_type"] == "concurrent_parallel"
    assert [s["execution_mode"] for s in p_par["steps"]] == ["parallel", "parallel"]
    assert validate_capability_plan(p_par, cap_reg) == []

    # 4. Cross-time / cross-venue independent non-concurrent multi-intent
    p_ind = build_capability_plan_from_gold(
        {
            "target_date": "2026-03-20",
            "start_time": "14:00",
            "end_time": "15:00",
            "duration_min": 60,
            "multi_intent_relation": "independent_non_concurrent",
            "multi_intents": [
                {
                    "app": "腾讯会议",
                    "sub_service": "视频会议",
                    "business_id": "meeting",
                    "target_date": "2026-03-20",
                    "start_time": "14:00",
                    "end_time": "15:00",
                    "duration_min": 60,
                    "venue": "公司会议室",
                    "kqi": {"resolution": 1080, "rtt_ms": 50},
                },
                {
                    "app": "爱奇艺",
                    "sub_service": "视频播放",
                    "business_id": "video",
                    "target_date": "2026-03-20",
                    "start_time": "20:00",
                    "end_time": "21:30",
                    "duration_min": 90,
                    "venue": "家里客厅",
                    "kqi": {"resolution": 1080, "rtt_ms": 80},
                },
            ],
        }
    )
    assert p_ind is not None
    assert p_ind["plan_type"] == "independent_non_concurrent"
    assert [s["execution_mode"] for s in p_ind["steps"]] == ["independent", "independent"]
    assert p_ind["steps"][0]["params"]["venue"] == "公司会议室"
    assert p_ind["steps"][1]["params"]["start_time"] == "20:00"
    assert validate_capability_plan(p_ind, cap_reg) == []

    # 5. Cycle detection & unknown domain detection
    cyclic = {
        "schema_version": "1.0",
        "plan_type": "sequential",
        "domains_involved": ["network_assurance", "unknown_domain"],
        "steps": [
            {
                "step_id": "s1",
                "domain": "network_assurance",
                "capability_id": "network_assurance.experience_assurance",
                "execution_mode": "sequential",
                "depends_on": ["s2"],
                "params": {},
            },
            {
                "step_id": "s2",
                "domain": "unknown_domain",
                "capability_id": "unknown_domain.op",
                "execution_mode": "sequential",
                "depends_on": ["s1"],
                "params": {},
            },
        ],
    }
    errs = validate_capability_plan(cyclic, cap_reg)
    assert any("CAP_PLAN_CYCLE_DETECTED" in e for e in errs)
    assert any("CAP_STEP_UNKNOWN_DOMAIN" in e for e in errs)


def test_mos_breakdown_matches_rule_engine() -> None:
    cfg = load_config()
    eng = BusinessRuleEngine(cfg["business_rules"])
    for biz_id, kqi in [
        ("meeting", {"resolution": 1080, "rtt_ms": 50}),
        ("video", {"resolution": 1080, "rtt_ms": 60, "buffer_ms": 1200}),
        ("game", {"rtt_ms": 30, "jitter_ms": 8}),
        ("openlive", {"resolution": 1080, "rtt_ms": 50}),
    ]:
        expected = eng.evaluate_mos(kqi, biz_id)
        bd = compute_mos_breakdown(kqi, biz_id, eng)
        assert bd is not None
        assert abs(bd["mos"] - round(expected, 3)) <= 0.002


def test_multi_intent_and_lazy_qa_workbench_e2e(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    dash_root = tmp_path / "lavish"
    res = run_pipeline(
        preset_path="configs/presets/minimal_20.json",
        cli_overrides=[
            f"paths.runs_dir={json.dumps(str(runs_dir))}",
            f"paths.dashboard_root={json.dumps(str(dash_root))}",
        ],
        dry_run=True,
        run_id="test_cap_qa_20",
    )
    assert res["summary"]["all_passed"] is True
    run_dir = Path(res["run_dir"])
    cfg = json.loads((run_dir / "resolved_config.json").read_text(encoding="utf-8"))
    eng = BusinessRuleEngine(cfg["business_rules"])

    # Check rag_rules exposes capability_registry while agent_inputs strips capability_plan
    rag_rules = json.loads((run_dir / "read_only_env" / "rag_rules.json").read_text(encoding="utf-8"))
    assert "capability_registry" in rag_rules
    for sp in ("Dev", "Eval", "Held-out"):
        ai_txt = (run_dir / "agent_inputs" / f"{sp}.jsonl").read_text(encoding="utf-8")
        assert '"capability_plan"' not in ai_txt

    # Inspect ground truth for BOTH concurrent_parallel and independent_non_concurrent
    rels: set[str] = set()
    all_samples = []
    for sp in ("Dev", "Eval", "Held-out"):
        for line in (run_dir / "eval_ground_truth" / f"{sp}.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            all_samples.append(row)
            for c in row["stage_b_eval_cases"]:
                assert "capability_plan" in c
                gt = c.get("gold_intent_template")
                if isinstance(gt, dict) and isinstance(gt.get("multi_intents"), list):
                    rels.add(gt.get("multi_intent_relation", "concurrent_parallel"))
    assert "concurrent_parallel" in rels
    assert "independent_non_concurrent" in rels

    # Verify dimension-driven modular storyline & rate fields (ul_kbps / dl_kbps)
    mod_counts = [len(u.get("active_storyline_modules") or []) for u in all_samples]
    assert min(mod_counts) < max(mod_counts), "Expected different users to activate different storyline modules"
    for u in all_samples:
        active_ids = {m["module_id"] for m in u["active_storyline_modules"]}
        ckpt_labels = {s["checkpoint_label"] for s in u["multi_point_snapshots"]}
        if "MOD_IMPLICIT_MIGRATION" not in active_ids:
            assert "Migration_Promoted" not in ckpt_labels
        for ev in u["stage_a_events"]:
            assert ev.get("module_id") in active_ids
            if ev["carrier"] == "ticket":
                assert "ul_kbps" in ev["ticket_payload"] and "dl_kbps" in ev["ticket_payload"]
        for c in u["stage_b_eval_cases"]:
            if c.get("gold_intent_template") is not None:
                assert c["user_simulator_spec"]["final_confirmation_required"] is True

    # Audit Stage A cooperation, memory lineage, and Stage B truth on first sample
    sample0 = all_samples[0]
    coop_rows = audit_stage_a_carrier_cooperation(sample0, eng)
    assert len(coop_rows) == len(sample0["stage_a_events"])
    assert all(r["status"] == "ok" for r in coop_rows), [r for r in coop_rows if r["status"] != "ok"]
    lineage_rows = audit_memory_blueprint_lineage(sample0)
    assert len(lineage_rows) >= 4
    assert all(r["status"] == "ok" for r in lineage_rows), [r for r in lineage_rows if r["status"] != "ok"]
    for c in sample0["stage_b_eval_cases"]:
        au = audit_stage_b_case(c, sample0, eng, cfg["capability_registry"], [])
        assert au["severity"] in ("red", "yellow", "green")
        assert au["hard_errors"] == []

    # Verify lazy-rendered QA workbench HTML contract
    wb_html = Path(res["workbench_path"]).read_text(encoding="utf-8")
    assert 'id="wb-data" type="application/json"' in wb_html
    assert 'id="mosBiz"' in wb_html and 'id="mosCalcOut"' in wb_html
    assert "capability_registry" in wb_html
    assert "单句独立非并发多意图" in wb_html or "跨时段/跨场所独立多意图拆分" in wb_html
    m = re.search(r'<script id="wb-data" type="application/json">(.*?)</script>', wb_html, re.S)
    assert m is not None
    wb_data = json.loads(m.group(1).replace("<\\/", "</"))
    assert len(wb_data["userOrder"]) == 20
    assert len(wb_data["triageOrder"]) == res["summary"]["total_sessions"]
    first_u = wb_data["users"][wb_data["userOrder"][0]]
    assert len(first_u["coop_rows"]) > 0
    assert len(first_u["lineage_rows"]) > 0
