"""Unit tests for factor_registry.py."""

from pathlib import Path

from src.factor_registry import (
    load_factor_table,
    load_selection_config,
    parse_l2_1_occupations,
    sample_factor_plan,
    sample_factor_plan_with_audit,
)

FACTOR_CSV = Path(__file__).resolve().parent.parent / "data" / "raw" / "two_layer_factors.csv"
SELECTION_CFG = Path(__file__).resolve().parent.parent / "configs" / "factor_selection.json"


def test_load_factor_table_and_occupations() -> None:
    specs = load_factor_table(FACTOR_CSV)
    assert len(specs) == 40
    assert "L1-1" in specs and "L2-18" in specs
    assert specs["L1-1"].phase == "Phase 1 核心"
    occs = parse_l2_1_occupations(specs)
    assert len(occs) == 8
    assert "程序员" in occs and "商务差旅人士" in occs


def test_sample_factor_plan_constraints() -> None:
    specs = load_factor_table(FACTOR_CSV)
    for i in range(40):
        plan = sample_factor_plan(f"seed_{i}", specs, unobserved_dims=["resolution_mode"])
        if plan["L1-1_time_span"] == "2 周":
            assert plan["L1-1.1_event_scale"] != "[30, 60]"
        if plan["L1-1_time_span"] == "6 月":
            assert plan["L1-1.1_event_scale"] != "[10, 15]"
        if plan["L1-1.1_event_scale"] == "[10, 15]":
            assert plan["L1-6.2_evidence_gap"] != "15~35"
        if plan["L1-3_branch_topology"] == "单主线":
            assert plan["L1-3.1_trigger_event"] is None
            assert plan["L1-3.2_branch_outcome"] is None
        if plan["L1-2_start_state"] == "冷启动":
            assert "①冷启动全空" in plan["L2-14_missing_forms"]


def test_selection_config_coupling_rules() -> None:
    specs = load_factor_table(FACTOR_CSV)
    cfg = load_selection_config(SELECTION_CFG)
    assert cfg["strategy_version"] == "v2_profile_coupled"
    metrics = {"n_cells": 9.0, "sessions_with_loss": 8.0, "daily_sessions": 4.5, "workday_share": 1.0}
    plan, matched = sample_factor_plan_with_audit("seed_test", specs, [], metrics, cfg)
    assert "high_mobility_multi_branch" in matched
    assert "signal_loss_causal_chain" in matched
    assert plan["L1-1_time_span"] in ("2 周", "1 月", "3 月", "6 月")
