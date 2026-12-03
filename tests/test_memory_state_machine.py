"""Tests for V3.1 zero-leakage fact ledger & frequency-band memory state machine."""

from __future__ import annotations

from src.pipeline.memory_state_machine import (
    DEFAULT_FREQUENCY_BANDS,
    apply_node_to_memory,
    classify_frequency_band,
    init_cold_memory_state,
    validate_memory_invariants,
)


def test_frequency_band_classification() -> None:
    assert classify_frequency_band(0, DEFAULT_FREQUENCY_BANDS) == "cold_start"
    assert classify_frequency_band(1, DEFAULT_FREQUENCY_BANDS) == "weak_confirm"
    assert classify_frequency_band(2, DEFAULT_FREQUENCY_BANDS) == "weak_confirm"
    assert classify_frequency_band(4, DEFAULT_FREQUENCY_BANDS) == "high_freq_fastpath"


def test_zero_venue_leakage_before_dialogue_binding() -> None:
    state = init_cold_memory_state()
    # Pure ticket arrives BEFORE any dialogue -> scope must remain cell-only!
    state, _ = apply_node_to_memory(
        state,
        {
            "node_id": "n1",
            "timestamp": "2026-01-05 19:00:00",
            "occurred_at": "2026-01-05 19:00:00",
            "carrier": "ticket",
            "role": "silent_ticket",
            "app": "tencentmeeting",
            "sub_service": "视频会议",
            "scope": "cell:460001A",
            "kpi": {"resolution": 720, "rtt_ms": 35},
            "cell_id": "460001A",
        },
    )
    assert "tencentmeeting|视频会议|cell:460001A" in state["semantic_memory"]["preferences"]
    assert state["cell_venue_bindings"] == {}

    # Dialogue at 19:45 books 20:00 session at venue "科技园会议室", followed by ticket at 20:00 -> binds cell <-> venue!
    state, _ = apply_node_to_memory(
        state,
        {
            "node_id": "n2",
            "timestamp": "2026-01-06 19:45:00",
            "occurred_at": "2026-01-06 20:00:00",
            "carrier": "dialogue",
            "role": "alias_dialogue",
            "app": "tencentmeeting",
            "sub_service": "视频会议",
            "scope": "场所_科技园会议室",
            "venue": "科技园会议室",
            "private_alias": "腾会",
            "kpi": {"resolution": 720, "rtt_ms": 35},
        },
    )
    state, evs = apply_node_to_memory(
        state,
        {
            "node_id": "n3",
            "timestamp": "2026-01-06 20:00:00",
            "occurred_at": "2026-01-06 20:00:00",
            "carrier": "ticket",
            "role": "silent_ticket",
            "app": "tencentmeeting",
            "sub_service": "视频会议",
            "scope": "cell:460001A",
            "kpi": {"resolution": 720, "rtt_ms": 35},
            "cell_id": "460001A",
        },
    )
    assert "460001A" in state["cell_venue_bindings"]
    assert state["cell_venue_bindings"]["460001A"]["venue"] == "科技园会议室"
    assert any(ev["op"] == "BIND_CELL_VENUE" for ev in evs)
    # V3.2 invariant: once cell <-> venue binds, old cell:<cid> key is merged & deleted (zero split duplicates)
    prefs = state["semantic_memory"]["preferences"]
    assert "tencentmeeting|视频会议|cell:460001A" not in prefs
    assert "tencentmeeting|视频会议|场所_科技园会议室" in prefs
    assert prefs["tencentmeeting|视频会议|场所_科技园会议室"]["occurrence_count"] == 3


def test_validate_memory_invariants_catches_duplicates_and_passes_clean() -> None:
    events = [{"carrier": "dialogue", "venue": "会议室", "timestamp": "2026-01-06 19:45:00"}]
    bad_snap = {
        "checkpoint_label": "StageA_End",
        "timestamp": "2026-01-06 20:00:00",
        "gold_memory_state": {
            "cell_venue_bindings": {"460001A": {"venue": "会议室", "bound_at": "2026-01-06 20:00:00"}},
            "semantic_memory": {
                "preferences": {
                    "tencentmeeting|视频会议|cell:460001A": {"app": "tencentmeeting", "scope": "cell:460001A"},
                    "tencentmeeting|视频会议|场所_会议室": {"app": "tencentmeeting", "scope": "场所_会议室"},
                },
                "superseded": [],
            },
        },
    }
    errs = validate_memory_invariants([bad_snap], events, {"会议室"})
    assert any("MEM_SPLIT_DUPLICATE_KEY" in e for e in errs)

    clean_snap = {
        "checkpoint_label": "StageA_End",
        "timestamp": "2026-01-06 20:00:00",
        "gold_memory_state": {
            "cell_venue_bindings": {"460001A": {"venue": "会议室", "bound_at": "2026-01-06 20:00:00"}},
            "semantic_memory": {
                "preferences": {
                    "tencentmeeting|视频会议|场所_会议室": {"app": "tencentmeeting", "scope": "场所_会议室"},
                },
                "superseded": [],
            },
        },
    }
    assert validate_memory_invariants([clean_snap], events, {"会议室"}) == []


def test_data_driven_implicit_migration_without_hint_flag() -> None:
    state = init_cold_memory_state()
    for i, day in enumerate((1, 2, 3, 4), 1):
        state, _ = apply_node_to_memory(
            state,
            {
                "node_id": f"n{i}",
                "timestamp": f"2026-01-0{day} 20:00:00",
                "carrier": "ticket",
                "role": "silent_ticket",
                "app": "youku_vod",
                "sub_service": "视频点播",
                "scope": "晚间固定娱乐",
                "kpi": {"resolution": 1080, "rtt_ms": 40},
                "cell_id": "460001A",
            },
        )
    assert "youku_vod|视频点播|晚间固定娱乐" in state["semantic_memory"]["preferences"]
    assert state["semantic_memory"]["preferences"]["youku_vod|视频点播|晚间固定娱乐"]["frequency_band"] == "high_freq_fastpath"

    for i, day in enumerate((10, 12, 14, 16), 5):
        state, _ = apply_node_to_memory(
            state,
            {
                "node_id": f"n{i}",
                "timestamp": f"2026-01-{day} 20:00:00",
                "carrier": "ticket",
                "role": "silent_ticket",
                "app": "bilibili_vod",
                "sub_service": "视频点播",
                "scope": "晚间固定娱乐",
                "kpi": {"resolution": 1080, "rtt_ms": 38},
                "cell_id": "460001A",
            },
        )
    prefs = state["semantic_memory"]["preferences"]
    assert "bilibili_vod|视频点播|晚间固定娱乐" in prefs
    assert "youku_vod|视频点播|晚间固定娱乐" not in prefs
    assert any(s["app"] == "youku_vod" and s["status"] == "superseded" for s in state["semantic_memory"]["superseded"])


def test_ttl_expiry_and_noise_invariance() -> None:
    state = init_cold_memory_state()
    state, _ = apply_node_to_memory(
        state,
        {
            "node_id": "n1",
            "timestamp": "2026-01-05 09:00:00",
            "carrier": "dialogue",
            "role": "branch_start",
            "app": "tencentmeeting",
            "sub_service": "视频会议",
            "scope": "办公",
            "kpi": {"resolution": 720, "rtt_ms": 40},
            "venue": "会议室",
            "expires_at": "2026-01-08 09:00:00",
        },
    )
    before_sem = state["semantic_memory"]
    state, _ = apply_node_to_memory(
        state,
        {
            "node_id": "n2",
            "timestamp": "2026-01-06 10:00:00",
            "carrier": "dialogue",
            "role": "hypothetical_consult",
            "app": "huya_live",
            "sub_service": "开直播推流",
            "venue": "客厅",
        },
    )
    assert state["semantic_memory"] == before_sem

    state, _ = apply_node_to_memory(
        state,
        {
            "node_id": "n3",
            "timestamp": "2026-01-09 10:00:00",
            "carrier": "ticket",
            "role": "short_ticket_noise",
            "app": "youku_vod",
            "sub_service": "视频点播",
            "cell_id": "460001A",
        },
    )
    assert "tencentmeeting|视频会议|办公" not in state["semantic_memory"]["preferences"]
    assert any(s["status"] == "expired" for s in state["semantic_memory"]["superseded"])
