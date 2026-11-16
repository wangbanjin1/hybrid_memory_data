"""Step 4: render timelines into EXP-aligned network tickets and multi-turn dialogues."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from src.templates.dialogue_templates import (
    BRANCH_TEMPLATES,
    CORRECTION_TEMPLATES,
    EVIDENCE_TEMPLATES,
    NOISE_TEMPLATES,
    REINFORCE_TEMPLATES,
)
from src.templates.llm_prompts import NOISE_SCENARIO_HINTS

logger = logging.getLogger(__name__)


def _det_unit(key: str) -> float:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / float(1 << 64)


def _render_ticket_record(
    node: dict[str, Any],
    persona: dict[str, Any],
    seq_idx: int,
) -> dict[str, Any]:
    """Build one real-EXP-aligned network ticket record with realistic variance."""
    anchors = persona["grounding_anchors"]
    unobs = set(persona["unobserved_dims"])
    dt = datetime.strptime(node["timestamp"], "%Y-%m-%d %H:%M:%S")
    utc_str = (dt - timedelta(hours=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
    local_str = dt.strftime("%Y/%m/%d %H:%M")

    app_cat = next(iter(anchors["app_usage_profile"]), "vod_streaming")
    rat_5g = float(anchors.get("rat_5g_share") or 0.9)
    latency_med = float(anchors.get("latency_ms_median") or 45.0)
    is_noise = node["role"] == "noise"

    u1 = _det_unit(f"{node['node_id']}:lat")
    u2 = _det_unit(f"{node['node_id']}:stall")
    u3 = _det_unit(f"{node['node_id']}:qoe")

    lat_scale = 0.78 + 0.52 * u1
    if not is_noise and u2 > 0.68:
        lat_scale += 0.35
    total_lat = max(12.0, latency_med * lat_scale)
    an_share = 0.34 + 0.14 * u3
    delay_an_ms = round(total_lat * an_share, 1)
    delay_dn_ms = round(total_lat * (1.0 - an_share), 1)

    if is_noise:
        stalling_s = 0.0
        qoe_val = int(round(88 + 8 * u3))
    elif u2 > 0.55:
        stalling_s = round(3.2 + 24.0 * ((u2 - 0.55) / 0.45), 1)
        qoe_val = int(round(70 + 14 * (1.0 - u2)))
    else:
        stalling_s = 0.0
        qoe_val = int(round(84 + 10 * u3))

    res_choices = ("1080p", "720p", "1080p")
    res_val = res_choices[int(u1 * len(res_choices)) % len(res_choices)]

    return {
        "record_id": f"EXP2026{dt.strftime('%m%d%H%M')}{persona['seed_id'][-4:]}{seq_idx:04d}",
        "start_time_utc": utc_str,
        "timestamp_local": local_str,
        "gpsi": persona["seed_id"].replace("seed_", ""),
        "apn": "cmnet",
        "snssai": "1-FFFFFF",
        "rat_type": "10" if rat_5g >= 0.5 else "6",
        "app_id": app_cat,
        "sub_app_id": node["app"],
        "tai": node["location"]["cell_id"][:11],
        "cell_id": node["location"]["cell_id"],
        "sub_app_eff_duration_s": round(node["duration_min"] * 60.0, 1),
        "delay_an_ms": delay_an_ms,
        "delay_dn_ms": delay_dn_ms,
        "avg_qoe": None if "stall_proxy.qoe_median" in unobs else qoe_val,
        "stalling_duration_s": None if "stall_proxy.stall_total_s" in unobs else stalling_s,
        "resolution": None if "resolution_mode" in unobs else res_val,
    }


def _render_dialogue_turns(
    node: dict[str, Any],
    persona: dict[str, Any],
    seq_idx: int,
) -> list[dict[str, Any]]:
    """Build multi-turn dialogue aligned with cross_memory_data invariants."""
    app_aliases = persona["aliases"]["app_aliases"].get(node["app"], [node["app"]])
    app_alias = app_aliases[seq_idx % len(app_aliases)]
    sensory = next(iter(persona["aliases"]["sensory_kqi_map"]), "别卡")
    venue = node["location"]["venue"]
    role = node["role"]

    if role == "noise":
        u_txt, a_txt = NOISE_TEMPLATES[seq_idx % len(NOISE_TEMPLATES)]
        return [
            {"turn_id": 1, "role": "user", "intent": "Chitchat_Or_Noise", "content": u_txt},
            {"turn_id": 2, "role": "assistant", "intent": "Acknowledge", "content": a_txt},
        ]

    if role == "reinforce":
        u1, a1, u2, a2 = REINFORCE_TEMPLATES[0]
        target = node["memory_snapshot_before"]["active_preferences"].get("latency_target", {}).get("value")
        target_hint = f"（目标时延{target}）" if target else ""
        return [
            {"turn_id": 1, "role": "user", "intent": "Report_Issue", "content": u1.format(venue=venue, app_alias=app_alias, sensory=sensory)},
            {"turn_id": 2, "role": "assistant", "intent": "Confirm_Slot", "content": a1.format(venue=venue, app_alias=app_alias, target_hint=target_hint)},
            {"turn_id": 3, "role": "user", "intent": "Confirm", "content": u2},
            {"turn_id": 4, "role": "assistant", "intent": "Acknowledge", "content": a2},
        ]

    if role in ("branch_start", "branch_step"):
        trig = persona["factor_plan"]["L1-3.1_trigger_event"] or "临时出差"
        u_txt, a_txt = BRANCH_TEMPLATES[0]
        return [
            {"turn_id": 1, "role": "user", "intent": "Set_Branch_Rule", "content": u_txt.format(trigger=trig, app_alias=app_alias)},
            {"turn_id": 2, "role": "assistant", "intent": "Acknowledge", "content": a_txt.format(trigger=trig)},
        ]

    if role == "correction":
        trig = persona["factor_plan"]["L1-3.1_trigger_event"] or "临时场景"
        idx = 0 if "SUPERSEDE" in str(node["memory_events_after"]) else 1
        u_txt, a_txt = CORRECTION_TEMPLATES[idx]
        return [
            {"turn_id": 1, "role": "user", "intent": "Explicit_Correction", "content": u_txt.format(trigger=trig, venue=venue, app_alias=app_alias)},
            {"turn_id": 2, "role": "assistant", "intent": "Acknowledge", "content": a_txt.format(venue=venue)},
        ]

    u_txt, a_txt = EVIDENCE_TEMPLATES[seq_idx % len(EVIDENCE_TEMPLATES)]
    return [
        {"turn_id": 1, "role": "user", "intent": "State_Preference", "content": u_txt.format(venue=venue, app_alias=app_alias, sensory=sensory)},
        {"turn_id": 2, "role": "assistant", "intent": "Acknowledge", "content": a_txt.format(venue=venue, app_alias=app_alias)},
    ]


def _build_dialogue_isolated_views(
    node: dict[str, Any],
    persona: dict[str, Any],
    seq_idx: int,
) -> dict[str, Any]:
    """Build cross_memory_data-style physical information isolation views."""
    app_aliases = persona["aliases"]["app_aliases"].get(node["app"], [node["app"]])
    app_alias = app_aliases[seq_idx % len(app_aliases)]
    sensory = next(iter(persona["aliases"]["sensory_kqi_map"]), "别卡")
    venue = node["location"]["venue"]
    role = node["role"]
    unobs = persona["unobserved_dims"]
    snap_before = node["memory_snapshot_before"]["active_preferences"]
    target = snap_before.get("latency_target", {}).get("value")

    if role == "noise":
        scenario = NOISE_SCENARIO_HINTS[seq_idx % len(NOISE_SCENARIO_HINTS)]
        return {
            "user_private_view": {"turn1_allowed_slots": {"scenario": scenario}, "turn1_forbidden_values": ["46000"]},
            "agent_observable_view": {"matched_memory": {}, "unobserved_dims": unobs},
        }
    if role == "reinforce":
        matched: dict[str, Any] = {"main_app": node["app"], "app_alias": app_alias}
        forbidden = ["1080p", "720p", "46000"]
        if target:
            matched["latency_target"] = target
            forbidden.extend([target, "50ms"])
        return {
            "user_private_view": {
                "turn1_allowed_slots": {"venue": venue, "app_alias": app_alias, "sensory": sensory},
                "turn1_forbidden_values": forbidden,
                "turn2_reveal_slots": {"confirm": True},
            },
            "agent_observable_view": {
                "matched_memory": matched,
                "unobserved_dims": unobs,
            },
        }
    if role in ("branch_start", "branch_step"):
        trig = persona["factor_plan"]["L1-3.1_trigger_event"] or "临时出差"
        return {
            "user_private_view": {"turn1_allowed_slots": {"trigger": trig, "app_alias": app_alias, "venue": venue}, "turn1_forbidden_values": ["46000"]},
            "agent_observable_view": {"matched_memory": snap_before, "unobserved_dims": unobs},
        }
    if role == "correction":
        trig = persona["factor_plan"]["L1-3.1_trigger_event"] or "临时场景"
        return {
            "user_private_view": {"turn1_allowed_slots": {"trigger": trig, "venue": venue, "app_alias": app_alias, "target_latency": "<=50ms"}, "turn1_forbidden_values": ["46000"]},
            "agent_observable_view": {"matched_memory": snap_before, "unobserved_dims": unobs},
        }
    return {
        "user_private_view": {
            "turn1_allowed_slots": {"venue": venue, "app_alias": app_alias, "sensory": sensory},
            "turn1_forbidden_values": ["<=50ms", "50ms", "1080p", "720p", "46000"],
        },
        "agent_observable_view": {"matched_memory": {}, "unobserved_dims": unobs},
    }


def render_persona_dataset(
    timeline_entry: dict[str, Any],
    persona: dict[str, Any],
) -> dict[str, Any]:
    """Render all nodes of one persona timeline into ticket + dialogue records."""
    rendered_nodes: list[dict[str, Any]] = []
    for idx, node in enumerate(timeline_entry["timeline"], start=1):
        entry = {
            "node_id": node["node_id"],
            "timestamp": node["timestamp"],
            "carrier": node["carrier"],
            "role": node["role"],
            "memory_snapshot_before": node["memory_snapshot_before"],
            "memory_events_after": node["memory_events_after"],
            "gold_memory_state_after": node["gold_memory_state_after"],
        }
        if node["carrier"] == "ticket":
            entry["ticket_record"] = _render_ticket_record(node, persona, idx)
        else:
            entry["isolated_views"] = _build_dialogue_isolated_views(node, persona, idx)
            entry["dialogue_turns"] = _render_dialogue_turns(node, persona, idx)
        rendered_nodes.append(entry)

    return {
        "persona_id": persona["persona_id"],
        "factor_plan": persona["factor_plan"],
        "unobserved_dims": persona["unobserved_dims"],
        "records": rendered_nodes,
    }


def render_dataset_file(
    timelines_path: Path,
    skeletons_path: Path,
    output_path: Path,
) -> dict[str, Any]:
    """Render full dual-track dataset from timelines.json and persona_skeletons.json."""
    tl_data = json.loads(timelines_path.read_text(encoding="utf-8"))
    sk_data = json.loads(skeletons_path.read_text(encoding="utf-8"))
    persona_map = {p["persona_id"]: p for p in sk_data["personas"]}

    samples = [
        render_persona_dataset(tl, persona_map[tl["persona_id"]])
        for tl in tl_data["timelines"]
    ]
    result = {
        "schema_version": "1.0",
        "sample_count": len(samples),
        "total_records": sum(len(s["records"]) for s in samples),
        "samples": samples,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(
        "Rendered %d dual-track samples (%d records) -> %s",
        len(samples),
        result["total_records"],
        output_path,
    )
    return result
