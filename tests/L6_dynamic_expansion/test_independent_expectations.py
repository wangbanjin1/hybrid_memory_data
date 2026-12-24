"""Independent-expectation tests for memory state updates (without reusing implementation helpers)."""

from __future__ import annotations

from copy import deepcopy

from src.pipeline.memory_state_machine import (
    apply_node_to_memory,
    init_cold_memory_state,
    validate_memory_invariants,
)


def test_independent_expected_memory_updates() -> None:
    """用手工独立构造的预期快照，逐阶段验证冷启动、cell-venue 绑定合并、噪声零副作用、高频跃迁与 TTL 过期。"""
    state = init_cold_memory_state()
    assert state["semantic_memory"]["preferences"] == {}
    assert state["semantic_memory"]["superseded"] == []
    assert state["cell_venue_bindings"] == {}

    events = [
        {
            "node_id": "ind_n1",
            "timestamp": "2026-02-01 19:00:00",
            "occurred_at": "2026-02-01 19:00:00",
            "carrier": "ticket",
            "role": "silent_ticket",
            "app": "tencentmeeting",
            "sub_service": "会议",
            "scope": "cell:460099Z",
            "kpi": {"resolution": 1080, "rtt_ms": 40},
            "cell_id": "460099Z",
        },
        {
            "node_id": "ind_n2",
            "timestamp": "2026-02-02 19:45:00",
            "occurred_at": "2026-02-02 20:00:00",
            "carrier": "dialogue",
            "role": "alias_dialogue",
            "app": "tencentmeeting",
            "sub_service": "会议",
            "scope": "场所_研发楼会议室",
            "venue": "研发楼会议室",
            "private_alias": "研会",
            "kpi": {"resolution": 1080, "rtt_ms": 40},
        },
        {
            "node_id": "ind_n3",
            "timestamp": "2026-02-02 20:00:00",
            "occurred_at": "2026-02-02 20:00:00",
            "carrier": "ticket",
            "role": "silent_ticket",
            "app": "tencentmeeting",
            "sub_service": "会议",
            "scope": "cell:460099Z",
            "kpi": {"resolution": 1080, "rtt_ms": 40},
            "cell_id": "460099Z",
        },
        {
            "node_id": "ind_n4",
            "timestamp": "2026-02-03 10:00:00",
            "carrier": "dialogue",
            "role": "hypothetical_consult",
            "app": "huya_live",
            "sub_service": "开直播",
            "venue": "研发楼会议室",
        },
        {
            "node_id": "ind_n5",
            "timestamp": "2026-02-03 11:00:00",
            "carrier": "ticket",
            "role": "short_ticket_noise",
            "app": "youku_vod",
            "sub_service": "视频",
            "cell_id": "460099Z",
        },
        {
            "node_id": "ind_n6",
            "timestamp": "2026-02-04 20:00:00",
            "occurred_at": "2026-02-04 20:00:00",
            "carrier": "ticket",
            "role": "silent_ticket",
            "app": "tencentmeeting",
            "sub_service": "会议",
            "scope": "cell:460099Z",
            "kpi": {"resolution": 1080, "rtt_ms": 40},
            "cell_id": "460099Z",
        },
        {
            "node_id": "ind_n7",
            "timestamp": "2026-02-05 09:00:00",
            "carrier": "dialogue",
            "role": "branch_start",
            "app": "dingtalk",
            "sub_service": "会议",
            "scope": "出差临时",
            "venue": "机场贵宾厅",
            "kpi": {"resolution": 720, "rtt_ms": 50},
            "expires_at": "2026-02-07 09:00:00",
        },
        {
            "node_id": "ind_n8",
            "timestamp": "2026-02-10 09:00:00",
            "carrier": "ticket",
            "role": "short_ticket_noise",
            "app": "youku_vod",
            "sub_service": "视频",
            "cell_id": "460099Z",
        },
    ]

    # Step 1: pure ticket -> only cell key, count=1, weak_confirm, zero venue binding
    state, _ = apply_node_to_memory(state, events[0])
    assert set(state["semantic_memory"]["preferences"]) == {"tencentmeeting|会议|cell:460099Z"}
    assert state["semantic_memory"]["preferences"]["tencentmeeting|会议|cell:460099Z"]["occurrence_count"] == 1
    assert state["semantic_memory"]["preferences"]["tencentmeeting|会议|cell:460099Z"]["frequency_band"] == "weak_confirm"
    assert state["cell_venue_bindings"] == {}

    # Step 2 + 3: dialogue + matching ticket -> binds cell <-> venue, merges old cell key, count=3
    state, _ = apply_node_to_memory(state, events[1])
    state, op_events = apply_node_to_memory(state, events[2])
    assert any(op["op"] == "BIND_CELL_VENUE" for op in op_events)
    assert state["cell_venue_bindings"]["460099Z"]["venue"] == "研发楼会议室"
    assert set(state["semantic_memory"]["preferences"]) == {"tencentmeeting|会议|场所_研发楼会议室"}
    merged_pref = state["semantic_memory"]["preferences"]["tencentmeeting|会议|场所_研发楼会议室"]
    assert merged_pref["occurrence_count"] == 3
    assert merged_pref["frequency_band"] == "moderate_confirm"

    # Step 4 + 5: hypothetical_consult & short_ticket_noise must have ZERO effect on semantic memory
    before_noise = deepcopy(state["semantic_memory"])
    state, _ = apply_node_to_memory(state, events[3])
    state, _ = apply_node_to_memory(state, events[4])
    assert state["semantic_memory"] == before_noise

    # Step 6: 4th occurrence on bound cell updates merged venue preference to count=4 -> high_freq_fastpath
    state, _ = apply_node_to_memory(state, events[5])
    pref_after_4 = state["semantic_memory"]["preferences"]["tencentmeeting|会议|场所_研发楼会议室"]
    assert pref_after_4["occurrence_count"] == 4
    assert pref_after_4["frequency_band"] == "high_freq_fastpath"

    # Step 7: temporary preference active before TTL
    state, _ = apply_node_to_memory(state, events[6])
    assert "dingtalk|会议|出差临时" in state["semantic_memory"]["preferences"]

    # Step 8: after TTL expiry (2026-02-10 > 2026-02-07), temporary preference moves to superseded(expired)
    state, _ = apply_node_to_memory(state, events[7])
    assert "dingtalk|会议|出差临时" not in state["semantic_memory"]["preferences"]
    assert any(
        s["app"] == "dingtalk" and s["status"] == "expired"
        for s in state["semantic_memory"]["superseded"]
    )

    # Independent invariant check on final snapshot
    snap = {
        "checkpoint_label": "StageA_End",
        "timestamp": "2026-02-10 09:00:00",
        "gold_memory_state": state,
    }
    assert validate_memory_invariants([snap], events, {"研发楼会议室", "机场贵宾厅"}) == []
