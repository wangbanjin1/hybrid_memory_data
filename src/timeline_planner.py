"""Step 3: extrapolate 3-day grounded anchors into longitudinal dual-track timelines."""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import math
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from src.templates.timeline_vocab import (
    CARRIER_TICKET_RATIO,
    EVENT_SCALE_BOUNDS,
    NOISE_DURATION_RANGE_MIN,
    NOISE_RATIO_MAP,
    NORMAL_DURATION_RANGE_MIN,
    TIME_SPAN_DAYS,
)

logger = logging.getLogger(__name__)


def _det_int(key: str, low: int, high: int) -> int:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return low + (int.from_bytes(digest[:4], "big") % (high - low + 1))


def _det_float(key: str) -> float:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / float(1 << 64)


def _compute_day_offsets(n_nodes: int, total_days: int, density: str) -> list[int]:
    """Compute day offsets respecting L1-1.2 density (均匀/忙闲交替/前密后疏/前疏后密)."""
    offsets: list[int] = []
    ext_count = max(1, n_nodes - 3)
    ext_span = max(1, total_days - 3)
    for idx in range(n_nodes):
        if idx < 3:
            offsets.append(idx)
            continue
        progress = (idx - 2) / ext_count
        if density == "前密后疏":
            warped = math.pow(progress, 1.7)
        elif density == "前疏后密":
            warped = math.pow(progress, 0.55)
        elif density == "忙闲交替":
            wave = 0.08 * math.sin(progress * 4.0 * math.pi)
            warped = min(1.0, max(0.0, progress + wave))
        else:
            warped = progress
        offsets.append(3 + int(round(warped * ext_span)))
    return offsets


def _pick_node_app(persona: dict[str, Any], role: str, idx: int) -> str:
    """Sample node app deterministically from frequent_apps weights."""
    freq_apps: dict[str, float] = persona["grounding_anchors"].get("frequent_apps") or {}
    if not freq_apps:
        return "general_app"
    items = list(freq_apps.items())
    if role == "evidence" and idx < 2:
        return items[0][0]
    total = sum(max(0.0, float(w)) for _, w in items)
    if total <= 0.0:
        return items[idx % len(items)][0]
    target = _det_float(f"{persona['persona_id']}:app:{idx}") * total
    acc = 0.0
    for app_name, weight in items:
        acc += max(0.0, float(weight))
        if target <= acc:
            return app_name
    return items[-1][0]


def _init_memory_state(persona: dict[str, Any]) -> dict[str, Any]:
    """Initialize memory state for L1-2 cold start vs warm start."""
    plan = persona["factor_plan"]
    active_prefs: dict[str, Any] = {}
    if plan["L1-2_start_state"] == "热启动":
        freq_apps = persona["grounding_anchors"].get("frequent_apps") or {}
        top_app = next(iter(freq_apps), "general_app")
        active_prefs["main_app"] = {
            "value": top_app,
            "status": "active",
            "count": 2,
            "strength": "weak",
            "source": "prior_cycle",
        }
    return {
        "active_preferences": active_prefs,
        "superseded_history": [],
        "unobserved_dims": {dim: None for dim in persona["unobserved_dims"]},
    }


def _assign_node_roles(
    n_nodes: int,
    factor_plan: dict[str, Any],
    persona_id: str,
) -> list[str]:
    """Assign lifecycle roles (evidence/reinforce/branch/correction/noise) to nodes."""
    noise_rate = NOISE_RATIO_MAP[factor_plan["L1-6.3_L2-15_noise_band"]]
    n_noise = max(1, int(round(n_nodes * noise_rate)))
    has_branch = factor_plan["L1-3_branch_topology"] != "单主线"
    has_corr = factor_plan["L1-4_trend"] != "平稳保持" or factor_plan["L1-5_causal_chain"] != "无"

    roles = ["evidence"] * min(3, n_nodes)
    if has_branch and len(roles) < n_nodes - n_noise:
        roles.append("branch_start")
    if has_corr and len(roles) < n_nodes - n_noise:
        roles.append("correction")

    while len(roles) < n_nodes - n_noise:
        roles.append("reinforce" if len(roles) % 2 == 0 else "branch_step" if has_branch else "reinforce")

    for idx in range(n_noise):
        pos = _det_int(f"{persona_id}:noise:{idx}", 1, len(roles))
        roles.insert(pos, "noise")
    return roles[:n_nodes]


def _assign_carriers(n_nodes: int, ratio_key: str) -> list[str]:
    """Assign 'ticket' or 'dialogue' to each node matching L1-6.1 ratio."""
    ticket_prob = CARRIER_TICKET_RATIO[ratio_key]
    n_tickets = int(round(n_nodes * ticket_prob))
    carriers = ["ticket" if i < n_tickets else "dialogue" for i in range(n_nodes)]
    if 0 < n_tickets < n_nodes:
        tickets = [c for c in carriers if c == "ticket"]
        dialogues = [c for c in carriers if c == "dialogue"]
        mixed: list[str] = []
        while tickets or dialogues:
            if tickets:
                mixed.append(tickets.pop(0))
            if dialogues:
                mixed.append(dialogues.pop(0))
        return mixed
    return carriers


def _apply_memory_transition(
    state: dict[str, Any],
    role: str,
    carrier: str,
    node_app: str,
    persona: dict[str, Any],
    timestamp: str,
) -> list[dict[str, Any]]:
    """Update gold_memory_state and return emitted memory_events_after."""
    events: list[dict[str, Any]] = []
    plan = persona["factor_plan"]
    active = state["active_preferences"]

    if role == "noise":
        events.append({"op": "IGNORE_NOISE", "reason": "short_or_non_preference", "ts": timestamp})
        return events

    if role == "evidence":
        slot = active.setdefault(
            "main_app",
            {"value": node_app, "status": "active", "count": 0, "strength": "weak", "source": carrier},
        )
        slot["count"] += 1
        slot["strength"] = "strong" if slot["count"] >= 3 else "weak"
        events.append({"op": "UPSERT_EVIDENCE", "slot": "main_app", "value": slot["value"], "count": slot["count"]})
    elif role == "branch_start":
        trig = plan["L1-3.1_trigger_event"] or "临时场景"
        active["branch_rule"] = {
            "value": f"{trig}_{node_app}_优先保障",
            "status": "active",
            "count": 1,
            "ttl_days": 14,
            "source": carrier,
        }
        events.append({"op": "ADD_BRANCH", "slot": "branch_rule", "trigger": trig, "app": node_app})
    elif role == "branch_step":
        branch = active.get("branch_rule")
        if branch and branch.get("status") == "active":
            branch["count"] = branch.get("count", 1) + 1
            events.append({"op": "REINFORCE_BRANCH", "slot": "branch_rule", "count": branch["count"]})
        else:
            slot = active.setdefault(
                "main_app",
                {"value": node_app, "status": "active", "count": 0, "strength": "weak", "source": carrier},
            )
            slot["count"] += 1
            slot["strength"] = "strong" if slot["count"] >= 3 else "weak"
            events.append({"op": "REINFORCE", "slot": "main_app", "count": slot["count"]})
    elif role == "correction":
        outcome = plan["L1-3.2_branch_outcome"]
        branch = active.get("branch_rule")
        if branch and branch.get("status") == "active" and outcome == "回原主线":
            old_val = branch["value"]
            branch["status"] = "superseded"
            state["superseded_history"].append({"slot": "branch_rule", "old_value": old_val, "ts": timestamp})
            events.append({"op": "SUPERSEDE", "slot": "branch_rule", "reason": "回原主线"})
        elif branch and branch.get("status") == "active" and outcome == "转新主线":
            old_main = active.get("main_app", {}).get("value")
            if old_main:
                state["superseded_history"].append({"slot": "main_app", "old_value": old_main, "ts": timestamp})
            active["main_app"] = {
                "value": node_app,
                "status": "active",
                "count": branch.get("count", 1) + 1,
                "strength": "strong",
                "source": "corrections",
            }
            branch["status"] = "promoted"
            events.append({"op": "PROMOTE_BRANCH", "slot": "main_app", "value": node_app, "reason": "转新主线"})
        elif branch and branch.get("status") == "active" and outcome == "周期性复现":
            branch["periodic_recurrence"] = True
            events.append({"op": "MARK_PERIODIC", "slot": "branch_rule", "reason": "周期性复现"})
        else:
            active["latency_target"] = {
                "value": "<=50ms",
                "status": "active",
                "source": "corrections",
                "ts": timestamp,
            }
            events.append({"op": "CORRECTION", "slot": "latency_target", "value": "<=50ms"})
    else:
        slot = active.get("main_app")
        if slot:
            slot["count"] += 1
            slot["strength"] = "strong" if slot["count"] >= 3 else "weak"
            events.append({"op": "REINFORCE", "slot": "main_app", "count": slot["count"]})
    return events


def plan_persona_timeline(
    persona: dict[str, Any],
    start_date: str = "2026-01-05",
) -> dict[str, Any]:
    """Build a factor-driven longitudinal timeline with gold memory snapshots."""
    plan = persona["factor_plan"]
    pid = persona["persona_id"]
    total_days = TIME_SPAN_DAYS[plan["L1-1_time_span"]]
    low_n, high_n = EVENT_SCALE_BOUNDS[plan["L1-1.1_event_scale"]]
    n_nodes = _det_int(f"{pid}:n_nodes", low_n, high_n)

    roles = _assign_node_roles(n_nodes, plan, pid)
    carriers = _assign_carriers(n_nodes, plan["L1-6.1_ticket_dialogue_ratio"])
    day_offsets = _compute_day_offsets(n_nodes, total_days, plan["L1-1.2_density"])

    base_dt = datetime.strptime(start_date, "%Y-%m-%d")
    active_hours = sorted(int(h) for h in persona["grounding_anchors"].get("active_hours", {"20": 1.0}))
    venues = persona["cell_venue_isolation"] or [{"ticket_cell_id": "CELL_00", "dialogue_venue": "默认场所"}]
    state = _init_memory_state(persona)

    nodes: list[dict[str, Any]] = []
    prev_ts_dt: datetime | None = None
    for idx in range(n_nodes):
        day_offset = day_offsets[idx]
        hour = active_hours[idx % len(active_hours)]
        ts_dt = base_dt + timedelta(days=day_offset, hours=hour, minutes=(idx * 7) % 55)
        if prev_ts_dt is not None and ts_dt <= prev_ts_dt:
            later_hours = [h for h in active_hours if h > prev_ts_dt.hour]
            cand = (
                base_dt + timedelta(days=day_offset, hours=later_hours[0], minutes=(idx * 7) % 55)
                if later_hours
                else None
            )
            ts_dt = (
                cand
                if (cand is not None and cand > prev_ts_dt)
                else prev_ts_dt + timedelta(minutes=25 + (idx * 5) % 20)
            )
        prev_ts_dt = ts_dt
        ts_str = ts_dt.strftime("%Y-%m-%d %H:%M:%S")

        role = roles[idx]
        carrier = carriers[idx]
        node_app = _pick_node_app(persona, role, idx)
        venue_entry = venues[idx % len(venues)]
        dur_bounds = NOISE_DURATION_RANGE_MIN if role == "noise" else NORMAL_DURATION_RANGE_MIN
        duration_min = _det_int(f"{pid}:dur:{idx}", dur_bounds[0], dur_bounds[1])

        snap_before = copy.deepcopy(state)
        events_after = _apply_memory_transition(state, role, carrier, node_app, persona, ts_str)
        snap_after = copy.deepcopy(state)

        location_payload = (
            {"cell_id": venue_entry["ticket_cell_id"]}
            if carrier == "ticket"
            else {"venue": venue_entry["dialogue_venue"]}
        )

        nodes.append(
            {
                "node_id": f"{pid}_n{idx + 1:02d}",
                "timestamp": ts_str,
                "epoch": "seed_3day" if idx < 3 else "extrapolated",
                "carrier": carrier,
                "role": role,
                "app": node_app,
                "duration_min": duration_min,
                "location": location_payload,
                "memory_snapshot_before": snap_before,
                "memory_events_after": events_after,
                "gold_memory_state_after": snap_after,
            }
        )

    return {
        "persona_id": pid,
        "factor_plan": plan,
        "total_days": total_days,
        "node_count": len(nodes),
        "timeline": nodes,
    }


def plan_timelines_file(input_path: Path, output_path: Path) -> dict[str, Any]:
    """Load persona_skeletons.json and write timelines.json."""
    payload = json.loads(input_path.read_text(encoding="utf-8"))
    personas = payload.get("personas", [])
    timelines = [plan_persona_timeline(p) for p in personas]

    result = {
        "schema_version": "1.0",
        "source_file": input_path.name,
        "persona_count": len(timelines),
        "total_nodes": sum(t["node_count"] for t in timelines),
        "timelines": timelines,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(
        "Planned %d timelines (%d total nodes) -> %s",
        len(timelines),
        result["total_nodes"],
        output_path,
    )
    return result
