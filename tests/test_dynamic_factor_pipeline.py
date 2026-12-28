"""Tests for factor-driven routing, 6D persona matching/synthesis, independent evidence
sufficiency auditing, counterfactual destruction, and real Studio QC gates."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta

from src.assessment_plan import profile_trial as pt
from src.pipeline.config import load_config
from src.pipeline.dynamic_engine import DynamicStory
from src.pipeline.dynamic_factor_pipeline import (
    audit_evidence_sufficiency,
    audit_profile_consistency,
    derive_matched_tasks,
    load_raw_persona_pool,
    match_and_bind_persona_6d,
    run_dynamic_qc_gate,
    validate_leaf_paths,
)
from src.pipeline.rolling_profile_builder import load_full_persona_pool
from src.pipeline.rule_engine import BusinessRuleEngine
from scripts.generate_dynamic_batch5 import _build_real_five_samples


def _build_five():
    cfg = load_config()
    re = BusinessRuleEngine(cfg["business_rules"])
    raw_pool = load_raw_persona_pool()
    enriched_pool = load_full_persona_pool(42)
    recs = _build_real_five_samples(raw_pool, enriched_pool, re)
    return recs, re, raw_pool, enriched_pool


def test_all_five_samples_have_100pct_real_leaf_paths_and_pass_all_gates():
    recs, re, _, _ = _build_five()
    assert len(recs) == 5
    for rec in recs:
        st: DynamicStory = rec["story"]
        leaf_errs = validate_leaf_paths(st.规划路径)
        assert leaf_errs == [], f"{st.故事线编号} non-leaf paths: {leaf_errs}"
        assert len(st.规划路径) >= 10
        qc = run_dynamic_qc_gate(st, rec["persona"], rec["bind"], re)
        assert qc["all_passed"], f"{st.故事线编号} QC failed: {qc['errors']}"
        assert qc["matched_tasks"], f"{st.故事线编号} must derive real matched_tasks"


def test_counterfactual_breaking_weekly_periodicity_fails_evidence_audit():
    """Exact counterfactual raised in audit: shifting REAL_005's 4 weekly Sunday tickets
    to Mon/Tue/Wed/Sun must FAIL ``audit_evidence_sufficiency`` even if reference_agent passes."""
    recs, re, _, _ = _build_five()
    r5 = next(r for r in recs if r["story"].故事线编号 == "REAL_005")
    broken = copy.deepcopy(r5["story"])

    # Shift E1 (+1d Mon), E2 (+2d Tue), E3 (+3d Wed), keep E4 (Sun)
    shifts = {"E1": 1, "E2": 2, "E3": 3}
    for ev in broken.事件:
        if ev.编号 in shifts:
            delta = timedelta(days=shifts[ev.编号])
            ev.发生时刻 = (datetime.fromisoformat(ev.发生时刻) + delta).isoformat()
            ev.可见时刻 = (datetime.fromisoformat(ev.可见时刻) + delta).isoformat()
            if isinstance(ev.内容, dict):
                ev.内容["start_time"] = ev.发生时刻
                ev.内容["end_time"] = ev.可见时刻
                ev.内容["uploaded_at"] = ev.可见时刻

    ok, errs = audit_evidence_sufficiency(broken, re)
    assert not ok
    assert any("PERIODIC_WEEKLY_BROKEN" in e for e in errs)


def test_counterfactual_late_receipt_invisible_and_non_leaf_path_fail_audit():
    recs, re, _, _ = _build_five()
    r2 = next(r for r in recs if r["story"].故事线编号 == "REAL_002")

    # (a) Delay E11 visibility past E14 -> must fail CITED_INVISIBLE_EVIDENCE
    broken_vis = copy.deepcopy(r2["story"])
    cur_dt = datetime.fromisoformat(broken_vis.事件[-1].发生时刻)
    for ev in broken_vis.事件:
        if ev.编号 == "E11":
            ev.可见时刻 = (cur_dt + timedelta(hours=2)).isoformat()
    ok_vis, errs_vis = audit_evidence_sufficiency(broken_vis, re)
    assert not ok_vis
    assert any("CITED_INVISIBLE_EVIDENCE" in e for e in errs_vis)

    # (b) Inject a non-leaf path -> must fail NON_LEAF_FACTOR_PATH
    broken_path = copy.deepcopy(r2["story"])
    broken_path.规划路径.append("故事线 / 事件关系 / 主线与支线关系 / 存在支线")
    ok_path, errs_path = audit_evidence_sufficiency(broken_path, re)
    assert not ok_path
    assert any("NON_LEAF_FACTOR_PATH" in e for e in errs_path)


def test_counterfactual_ttl_rollback_without_expired_ttl_fails_audit():
    recs, re, _, _ = _build_five()
    r3 = next(r for r in recs if r["story"].故事线编号 == "REAL_003")
    broken_ttl = copy.deepcopy(r3["story"])
    for ev in broken_ttl.事件:
        if ev.临时有效期至:
            ev.临时有效期至 = None
    ok, errs = audit_evidence_sufficiency(broken_ttl, re)
    assert not ok
    assert any("ROLLBACK_WITHOUT_EXPIRED_TTL" in e for e in errs)


def test_genuine_conditional_synthesis_when_pool_has_no_match():
    _, _, _, enriched_pool = _build_five()
    plan = pt.Plan(
        name="SYNTH_TEST",
        lines=(pt.Line(app="tencentmeeting", service="会议", hour=14, count=0, resolution=720, latency=40),),
    )
    # Empty raw pool forces genuine conditional synthesis (原表序号=None, seed=synth_*)
    persona, _, bind_res = match_and_bind_persona_6d(plan, "SYN_001", [], enriched_pool, {})
    assert bind_res["方式"] == "全新合成"
    assert bind_res["原表序号"] is None
    assert persona["source_seed_id"] == "synth_syn_001"
    assert "tencentmeeting" in persona["dominant_apps"]
