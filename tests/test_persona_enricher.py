"""Unit tests for Step 2 semantic persona enrichment."""

from pathlib import Path

from src.factor_registry import load_factor_table
from src.persona_enricher import enrich_seed_profile, enrich_seeds_file

FACTOR_CSV = Path(__file__).resolve().parent.parent / "data" / "raw" / "two_layer_factors.csv"


def test_enrich_seed_profile_isolation_and_consistency() -> None:
    specs = load_factor_table(FACTOR_CSV)
    seed = {
        "seed_id": "seed_999",
        "source_user_id": "999",
        "identity": {"user_id": "999", "device_fingerprint": "dev999"},
        "observed_window": {"active_days": 3, "n_sessions": 10},
        "app_behavior": {
            "app_usage_profile": {"mobile_game": 0.9, "vod_streaming": 0.1},
            "frequent_apps": {"wangzherongyao_game": 0.8},
        },
        "spatio_temporal": {
            "active_hours": {"20": 0.6, "21": 0.4},
            "data_consumption": {"daily_gb": 2.0},
            "recurrent_cells": {"pairs": {"CELL01|evening": 5, "CELL02|daytime": 2}},
            "workday_vs_weekend": {"pattern": "workday_dominant"},
        },
        "network_exp": {
            "latency_profile": {"median_ms": 42.0},
            "rat_preference": {"5g_share": 1.0},
        },
        "audit": {"unobserved_dims": ["resolution_mode"], "pending_metrics": []},
    }
    sk = enrich_seed_profile(seed, specs)
    assert sk["static_profile"]["occupation"] == "游戏主播"
    assert sk["static_profile"]["plan"]["data_cap_gb"] >= 90
    assert sk["cell_venue_isolation"][0]["ticket_cell_id"] == "CELL01"
    assert sk["cell_venue_isolation"][0]["dialogue_venue"] == "家中客厅沙发"
    assert "wangzherongyao_game" in sk["aliases"]["app_aliases"]
    assert sk["unobserved_dims"] == ["resolution_mode"]
    assert "L1-1_time_span" in sk["factor_plan"]


def test_enrich_seeds_file_end_to_end(tmp_path: Path) -> None:
    in_path = Path(__file__).resolve().parent.parent / "data" / "processed" / "seed_profiles.json"
    out_path = tmp_path / "persona_skeletons.json"
    res = enrich_seeds_file(in_path, out_path, FACTOR_CSV)
    assert res["persona_count"] == 20
    assert out_path.exists()
