"""Tests for pure data-driven three-tier memory state machine."""

from __future__ import annotations

from src.pipeline.memory_state_machine import apply_node_to_memory, init_cold_memory_state


def test_data_driven_implicit_migration_without_hint_flag() -> None:
    state = init_cold_memory_state()
    # 3 smooth tickets on youku_vod establish active preference
    for i, day in enumerate((1, 2, 3), 1):
        state, _ = apply_node_to_memory(
            state,
            {
                "node_id": f"n{i}",
                "timestamp": f"2026-01-0{day} 20:00:00",
                "carrier": "ticket",
                "role": "silent_ticket",
                "app": "youku_vod",
                "sub_service": "视频点播",
                "scope": "晚间娱乐",
                "kpi": {"resolution": 1080, "rtt_ms": 50},
                "cell_id": "460001A",
            },
            n_min=3,
        )
    assert "youku_vod|视频点播|晚间娱乐" in state["semantic_memory"]["preferences"]
    assert state["semantic_memory"]["preferences"]["youku_vod|视频点播|晚间娱乐"]["status"] == "active"

    # Switch purely via 3 tickets on bilibili_vod (NO implicit_migration hint flag!)
    for i, day in enumerate((10, 12, 14), 4):
        state, _ = apply_node_to_memory(
            state,
            {
                "node_id": f"n{i}",
                "timestamp": f"2026-01-{day} 20:00:00",
                "carrier": "ticket",
                "role": "silent_ticket",
                "app": "bilibili_vod",
                "sub_service": "视频点播",
                "scope": "晚间娱乐",
                "kpi": {"resolution": 1080, "rtt_ms": 40},
                "cell_id": "460001A",
            },
            n_min=3,
        )
    prefs = state["semantic_memory"]["preferences"]
    assert "bilibili_vod|视频点播|晚间娱乐" in prefs
    assert "youku_vod|视频点播|晚间娱乐" not in prefs
    assert any(s["app"] == "youku_vod" and s["status"] == "superseded" for s in state["semantic_memory"]["superseded"])


def test_cross_app_explicit_correction_and_ttl_expiry_and_noise_invariance() -> None:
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
    # Unrelated scope should remain protected during explicit correction on 办公
    state, _ = apply_node_to_memory(
        state,
        {
            "node_id": "n2",
            "timestamp": "2026-01-05 20:00:00",
            "carrier": "dialogue",
            "role": "branch_start",
            "app": "bilibili_vod",
            "sub_service": "视频点播",
            "scope": "居家",
            "kpi": {"resolution": 1080, "rtt_ms": 50},
            "venue": "客厅",
        },
    )
    # Noise node must not change semantic or procedural memory
    before_sem = state["semantic_memory"]
    state, _ = apply_node_to_memory(
        state,
        {
            "node_id": "n3",
            "timestamp": "2026-01-06 10:00:00",
            "carrier": "dialogue",
            "role": "hypothetical_consult",
            "app": "huya_live",
            "sub_service": "开直播推流",
            "venue": "客厅",
        },
    )
    assert state["semantic_memory"] == before_sem

    # Negative preference isolated from positive preferences
    state, _ = apply_node_to_memory(
        state,
        {
            "node_id": "n4",
            "timestamp": "2026-01-06 12:00:00",
            "carrier": "dialogue",
            "role": "negative_preference",
            "app": "youku_vod",
            "sub_service": "视频点播",
            "scope": "居家",
            "venue": "客厅",
        },
    )
    assert "NEG|youku_vod|视频点播|居家" in state["semantic_memory"]["negative_preferences"]

    # After expiry timestamp (2026-01-09), 办公 TTL rule auto-expires while 居家 stays intact
    state, _ = apply_node_to_memory(
        state,
        {
            "node_id": "n5",
            "timestamp": "2026-01-09 09:00:00",
            "carrier": "dialogue",
            "role": "explicit_correction",
            "app": "dingtalk_meeting",
            "sub_service": "视频会议",
            "scope": "办公",
            "kpi": {"resolution": 720, "rtt_ms": 35},
            "venue": "会议室",
        },
    )
    assert "dingtalk_meeting|视频会议|办公" in state["semantic_memory"]["preferences"]
    assert "bilibili_vod|视频点播|居家" in state["semantic_memory"]["preferences"]
    assert any(s["status"] == "expired" and s["app"] == "tencentmeeting" for s in state["semantic_memory"]["superseded"])
