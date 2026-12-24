"""Unit tests for the 5-slot intent expression spec sync, override layer, and two-level quota sampler."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from src.pipeline.config import load_config
from src.pipeline.expression_sampler import expand_stable_id_refs, sample_expression_plan
from src.pipeline.expression_spec_sync import (
    allocate_next_factor_id,
    apply_expression_override,
    parse_expression_derivation_workbook,
)
from src.web.app import create_app


def test_parse_expression_excel_and_probability_conservation() -> None:
    excel_path = Path("docs/意图表达维度推导.xlsx")
    assert excel_path.exists()
    spec = parse_expression_derivation_workbook(excel_path)
    summary = spec["summary"]

    assert summary["theoretical_combinations"] == 360
    assert summary["forbidden_combinations"] == 144
    assert summary["valid_combinations"] == 216
    assert abs(summary["total_prob_check"] - 1.0) < 1e-5
    assert summary["factor_total"] == 146
    assert summary["factor_by_status"]["自顶向下已有基线"] == 135
    assert summary["factor_by_status"]["外部反哺待审核"] == 11
    assert spec["top_15"][0]["combo_key"] == "A1|B3|C1|D1|E2"
    assert spec["top_15"][0]["suggested_quota"] == 58


def test_non_destructive_override_and_stable_id_allocation() -> None:
    spec = parse_expression_derivation_workbook(Path("docs/意图表达维度推导.xlsx"))
    next_p2 = allocate_next_factor_id(spec["factors"], "② 诉求主干（必选·互斥）")
    assert next_p2 == "P2_043"

    merged = apply_expression_override(
        spec,
        {
            "state_weight_overrides": {"A1": 0.80, "A2": 0.20},
            "base_sample_total": 500,
            "factor_status_overrides": {"P2_038": "正式启用"},
            "custom_factors": [
                {
                    "id": next_p2,
                    "source_status": "外部反哺待审核",
                    "formula_slot": "② 诉求主干（必选·互斥）",
                    "subcategory": "异常与对比",
                    "label": "对比此前承诺与当前落差",
                    "decision_basis": "单句文本",
                    "linked_axes": "沟通方式与态度",
                    "example": "明明显示保障已开启怎么还在卡？",
                }
            ],
        },
    )
    assert merged["summary"]["factor_total"] == 147
    assert abs(merged["summary"]["total_prob_check"] - 1.0) < 1e-5
    p2_038 = next(f for f in merged["factors"] if f["id"] == "P2_038")
    assert p2_038["source_status"] == "正式启用"
    assert merged["base_sample_total"] == 500


def test_two_level_sampler_and_id_expansion() -> None:
    assert expand_stable_id_refs("P2_001–P2_003,P2_037") == ["P2_001", "P2_002", "P2_003", "P2_037"]
    spec = parse_expression_derivation_workbook(Path("docs/意图表达维度推导.xlsx"))
    plan = sample_expression_plan(spec, total_samples=1000, seed=42, include_pending=True)
    assert plan["valid_combos_covered"] == 216
    assert plan["actual_total"] == 1020
    assert plan["coverage_ratio"] >= 0.90


def test_api_get_and_sample_preview() -> None:
    app = create_app()
    with TestClient(app) as client:
        res = client.get("/api/paradigms/expression-spec")
        assert res.status_code == 200
        body = res.json()
        assert body["summary"]["valid_combinations"] == 216
        assert body["summary"]["factor_total"] >= 146

        prev = client.post(
            "/api/paradigms/expression-spec/sample-preview",
            json={"total_samples": 500, "seed": 123, "include_pending": True},
        )
        assert prev.status_code == 200
        assert prev.json()["valid_combos_covered"] == 216
        assert len(prev.json()["sample_cards"]) == 24
