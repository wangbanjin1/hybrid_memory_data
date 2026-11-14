"""Unit tests for Step 1 profile normalization."""

from pathlib import Path

from src.profile_normalizer import normalize_profiles_file, normalize_user_profile


def test_normalize_user_profile_tracks_unobserved_and_pending() -> None:
    raw = {
        "user_id": "1001",
        "dim_a_identity": {"user_id": "1001", "device_fingerprint": "dev1"},
        "dim_b_app_behavior": {"app_session_stats": {"sessions": 10}},
        "dim_c_spatio_temporal": {"dependency": {"active_days": 3}},
        "dim_d_network_exp": {
            "resolution_mode": {"mode_value": None},
            "stall_proxy": {"stall_ratio": 0.5, "stall_total_s": 12.0, "qoe_median": None},
            "delay_ul_dl_ratio": {"median_ratio": 0.9, "_source": "pending"},
        },
        "meta": {"n_sessions": 10},
    }
    seed = normalize_user_profile(raw)
    assert seed["seed_id"] == "seed_1001"
    assert seed["observed_window"] == {"active_days": 3, "n_sessions": 10}
    assert seed["audit"]["unobserved_dims"] == ["resolution_mode", "stall_proxy.qoe_median"]
    assert seed["audit"]["pending_metrics"] == ["delay_ul_dl_ratio"]
    assert "_source" not in seed["network_exp"]["delay_ul_dl_ratio"]


def test_normalize_profiles_file_end_to_end(tmp_path: Path) -> None:
    raw_path = Path(__file__).resolve().parent.parent / "data" / "raw" / "user_profiles.json"
    out_path = tmp_path / "seed_profiles.json"
    res = normalize_profiles_file(raw_path, out_path)
    assert res["seed_count"] == 20
    assert out_path.exists()
