"""Pure data-driven three-tier memory state machine (no generator hint flags)."""

from __future__ import annotations

import copy
from typing import Any

NOISE_ROLES: set[str] = {
    "short_ticket_noise",
    "parallel_unrelated_ticket",
    "hypothetical_consult",
    "chitchat_or_ood",
}

DIALOGUE_MANDATORY_ROLES: set[str] = {
    "branch_start",
    "explicit_correction",
    "explicit_supersede",
    "negative_preference",
    "hypothetical_consult",
    "chitchat_or_ood",
    "clarify_learn",
    "alias_dialogue",
    "dual_source_conflict_dialogue",
}

EVIDENCE_RANK = {
    "corrections": 4,
    "dialogue_and_ticket": 3,
    "dialogue_explicit": 2,
    "ticket_accumulated": 1,
}


def init_cold_memory_state() -> dict[str, Any]:
    """Cold-start empty three-tier memory state."""
    return {
        "episodic_memory": [],
        "semantic_memory": {
            "preferences": {},
            "negative_preferences": {},
            "expressions": {},
            "superseded": [],
            "conflict_log": [],
        },
        "procedural_memory": [],
    }


def _expire_ttl_rules(state: dict[str, Any], current_ts: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    prefs = state["semantic_memory"]["preferences"]
    for key in list(prefs.keys()):
        entry = prefs[key]
        exp_ts = entry.get("expires_at")
        if exp_ts and current_ts >= exp_ts and entry.get("status") == "active":
            old = prefs.pop(key)
            old["status"] = "expired"
            old["t_invalid"] = exp_ts
            state["semantic_memory"]["superseded"].append(old)
            events.append({"op": "EXPIRE_TTL_PREF", "key": key, "t_invalid": exp_ts})
    return events


def _supersede_scope_active(
    state: dict[str, Any],
    scope: str,
    exclude_key: str | None,
    ts: str,
    ep_id: str,
    reason: str,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    prefs = state["semantic_memory"]["preferences"]
    for key in list(prefs.keys()):
        if key == exclude_key:
            continue
        if prefs[key]["scope"] == scope and prefs[key]["status"] == "active":
            old = prefs.pop(key)
            old["status"] = "superseded"
            old["t_invalid"] = ts
            old["superseded_reason"] = reason
            old["source_episodes"].append(ep_id)
            state["semantic_memory"]["superseded"].append(old)
            events.append({"op": "SUPERSEDE_PREF", "key": key, "reason": reason, "t_invalid": ts})
    return events


def _upsert_preference(
    state: dict[str, Any],
    app: str,
    sub_service: str,
    scope: str,
    kpi: dict[str, Any],
    ep_id: str,
    ts: str,
    source_channel: str,
    explicit: bool,
    n_min: int,
    ttl_days: int | None = None,
    expires_at: str | None = None,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    key = f"{app}|{sub_service}|{scope}"
    prefs = state["semantic_memory"]["preferences"]

    if key in prefs:
        entry = prefs[key]
        if ep_id not in entry["source_episodes"]:
            entry["source_episodes"].append(ep_id)
        entry["count"] = len(entry["source_episodes"])
        entry["last_seen"] = ts
        if entry["source_channel"] != source_channel:
            entry["source_channel"] = "dialogue_and_ticket"
        if explicit and kpi:
            entry["kpi"] = copy.deepcopy(kpi)
        if entry["status"] == "candidate" and (explicit or entry["count"] >= n_min):
            entry["status"] = "active"
            events.append({"op": "PROMOTE_TO_LONG_TERM", "key": key, "count": entry["count"], "ts": ts})
        else:
            events.append({"op": "REINFORCE_EVIDENCE", "key": key, "count": entry["count"], "ts": ts})
        return events

    status = "active" if explicit else "candidate"
    prefs[key] = {
        "key": key,
        "app": app,
        "sub_service": sub_service,
        "scope": scope,
        "kpi": copy.deepcopy(kpi),
        "status": status,
        "t_valid": ts,
        "t_invalid": None,
        "expires_at": expires_at,
        "ttl_days": ttl_days,
        "source_channel": source_channel,
        "source_episodes": [ep_id],
        "count": 1,
        "first_seen": ts,
        "last_seen": ts,
    }
    events.append({"op": "SET_ACTIVE_PREF" if status == "active" else "UPSERT_CANDIDATE", "key": key, "ts": ts})
    return events


def _check_data_driven_implicit_migration(
    state: dict[str, Any],
    new_key: str,
    scope: str,
    ts: str,
    ep_id: str,
) -> list[dict[str, Any]]:
    """Pure data-driven migration: when a new app in same scope hits active after old app went silent."""
    prefs = state["semantic_memory"]["preferences"]
    new_entry = prefs.get(new_key)
    if not new_entry or new_entry["status"] != "active":
        return []
    events: list[dict[str, Any]] = []
    for old_key in list(prefs.keys()):
        if old_key == new_key:
            continue
        old = prefs[old_key]
        if old["scope"] == scope and old["status"] == "active" and old.get("expires_at") is None:
            # Data-driven trigger: new preference started AFTER old preference's last occurrence.
            if new_entry["first_seen"] > old["last_seen"]:
                popped = prefs.pop(old_key)
                popped["status"] = "superseded"
                popped["t_invalid"] = ts
                popped["superseded_reason"] = "data_driven_implicit_migration"
                state["semantic_memory"]["superseded"].append(popped)
                events.append({
                    "op": "IMPLICIT_MIGRATION_SUPERSEDE",
                    "old_key": old_key,
                    "new_key": new_key,
                    "ts": ts,
                })
    return events


def apply_node_to_memory(
    state: dict[str, Any],
    node: dict[str, Any],
    n_min: int = 3,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Deterministic transition from one Stage A event node to updated 3-tier memory state."""
    new_state = copy.deepcopy(state)
    ts = node["timestamp"]
    ep_id = node["node_id"]
    role = node["role"]
    carrier = node["carrier"]
    events: list[dict[str, Any]] = _expire_ttl_rules(new_state, ts)

    if role in NOISE_ROLES:
        if role == "hypothetical_consult":
            new_state["episodic_memory"].append({
                "ep_id": ep_id,
                "occurred_at": ts,
                "mentioned_at": ts,
                "carrier": carrier,
                "executed": False,
                "run_status": "not_executed_consult",
                "app": node.get("app"),
                "sub_service": node.get("sub_service"),
                "kpi": node.get("kpi"),
            })
        events.append({"op": "IGNORE_NOISE", "role": role, "ts": ts})
        return new_state, events

    # Record valid episodic event with strict physical location isolation.
    new_state["episodic_memory"].append({
        "ep_id": ep_id,
        "occurred_at": node.get("occurred_at", ts),
        "mentioned_at": ts,
        "carrier": carrier,
        "executed": node.get("executed", True),
        "run_status": node.get("run_status", "smooth"),
        "app": node.get("app"),
        "sub_service": node.get("sub_service"),
        "scope": node.get("scope", "global"),
        "kpi": copy.deepcopy(node.get("kpi")),
        "cell_id": node.get("cell_id") if carrier == "ticket" else None,
        "venue": node.get("venue") if carrier == "dialogue" else None,
    })

    if node.get("passive_degradation"):
        events.append({"op": "RECORD_PASSIVE_DEGRADATION_ONLY", "ep_id": ep_id, "ts": ts})
        return new_state, events

    app = node.get("app")
    sub_svc = node.get("sub_service", "默认业务")
    scope = node.get("scope", "global")
    kpi = node.get("kpi") or {}

    if role == "alias_dialogue" and node.get("private_alias"):
        alias = node["private_alias"]
        new_state["semantic_memory"]["expressions"][alias] = {
            "alias": alias,
            "target_app": app,
            "target_sub_service": sub_svc,
            "scope": scope,
            "t_valid": ts,
            "source_episodes": [ep_id],
        }
        events.append({"op": "UPSERT_EXPRESSION", "alias": alias, "target": f"{app}|{sub_svc}", "ts": ts})

    if role == "negative_preference" and app:
        neg_key = f"NEG|{app}|{sub_svc}|{scope}"
        new_state["semantic_memory"]["negative_preferences"][neg_key] = {
            "key": neg_key,
            "app": app,
            "sub_service": sub_svc,
            "scope": scope,
            "polarity": -1,
            "reason": node.get("neg_reason", "用户明确排斥或禁止自动保障"),
            "t_valid": ts,
            "source_episodes": [ep_id],
        }
        events.append({"op": "SET_NEGATIVE_PREF", "key": neg_key, "ts": ts})
    elif role == "branch_start" and app:
        events.extend(_upsert_preference(
            new_state, app, sub_svc, scope, kpi, ep_id, ts,
            source_channel="dialogue_explicit",
            explicit=True,
            n_min=n_min,
            ttl_days=node.get("ttl_days"),
            expires_at=node.get("expires_at"),
        ))
    elif role == "explicit_supersede":
        target_scope = node.get("supersede_scope", scope)
        events.extend(_supersede_scope_active(new_state, target_scope, None, ts, ep_id, "explicit_supersede"))
    elif role == "explicit_correction" and app:
        # Supports BOTH same-app KPI update AND cross-app replacement within the same scope.
        new_key = f"{app}|{sub_svc}|{scope}"
        events.extend(_supersede_scope_active(new_state, scope, new_key, ts, ep_id, "explicit_correction"))
        events.extend(_upsert_preference(
            new_state, app, sub_svc, scope, kpi, ep_id, ts,
            source_channel="corrections",
            explicit=True,
            n_min=n_min,
        ))
    elif role == "dual_source_conflict_dialogue" and app:
        new_key = f"{app}|{sub_svc}|{scope}"
        existing = new_state["semantic_memory"]["preferences"].get(new_key)
        if existing and existing.get("status") == "active":
            new_state["semantic_memory"]["conflict_log"].append({
                "key": new_key,
                "ts": ts,
                "existing_source": existing["source_channel"],
                "existing_kpi": copy.deepcopy(existing["kpi"]),
                "incoming_source": "dialogue_explicit",
                "incoming_kpi": copy.deepcopy(kpi),
                "resolution": "dialogue_explicit_wins_over_ticket"
                if EVIDENCE_RANK["dialogue_explicit"] >= EVIDENCE_RANK.get(existing["source_channel"], 1)
                else "existing_higher_priority_kept",
                "ep_id": ep_id,
            })
            if EVIDENCE_RANK["dialogue_explicit"] >= EVIDENCE_RANK.get(existing["source_channel"], 1):
                existing["kpi"] = copy.deepcopy(kpi)
                existing["source_channel"] = "dialogue_and_ticket"
                existing["last_seen"] = ts
                existing["source_episodes"].append(ep_id)
            events.append({"op": "RESOLVE_DUAL_SOURCE_CONFLICT", "key": new_key, "ts": ts})
        else:
            events.extend(_upsert_preference(
                new_state, app, sub_svc, scope, kpi, ep_id, ts,
                source_channel="dialogue_explicit", explicit=True, n_min=n_min,
            ))
    elif app and role not in ("clarify_learn",):
        src = "ticket_accumulated" if carrier == "ticket" else "dialogue_explicit"
        events.extend(_upsert_preference(
            new_state, app, sub_svc, scope, kpi, ep_id, ts,
            source_channel=src, explicit=False, n_min=n_min,
        ))
        new_key = f"{app}|{sub_svc}|{scope}"
        events.extend(_check_data_driven_implicit_migration(new_state, new_key, scope, ts, ep_id))

    if node.get("procedural_lesson"):
        lesson = copy.deepcopy(node["procedural_lesson"])
        lesson["created_at"] = ts
        lesson["source_episode"] = ep_id
        lesson.setdefault("status", "active")
        if lesson.get("invalidates_strategy_id"):
            for old_proc in new_state["procedural_memory"]:
                if old_proc["strategy_id"] == lesson["invalidates_strategy_id"]:
                    old_proc["status"] = "invalidated"
                    old_proc["invalidated_at"] = ts
        new_state["procedural_memory"].append(lesson)
        events.append({"op": "ADD_PROCEDURAL_STRATEGY", "strategy_id": lesson["strategy_id"], "ts": ts})

    return new_state, events


def run_state_machine(
    nodes: list[dict[str, Any]],
    n_min: int = 3,
    checkpoint_indices: dict[str, int] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    """Stream all Stage A nodes from cold start and capture requested checkpoints."""
    state = init_cold_memory_state()
    enriched: list[dict[str, Any]] = []
    snapshots: list[dict[str, Any]] = []
    idx_to_labels: dict[int, list[str]] = {}
    for label, idx in (checkpoint_indices or {}).items():
        idx_to_labels.setdefault(idx, []).append(label)

    for i, node in enumerate(nodes):
        after, evs = apply_node_to_memory(state, node, n_min=n_min)
        n_out = copy.deepcopy(node)
        n_out["memory_events"] = evs
        n_out["gold_semantic_count"] = len(after["semantic_memory"]["preferences"])
        n_out["gold_superseded_count"] = len(after["semantic_memory"]["superseded"])
        n_out["gold_procedural_count"] = len(after["procedural_memory"])
        enriched.append(n_out)
        state = after
        if i in idx_to_labels:
            for label in idx_to_labels[i]:
                snapshots.append({
                    "checkpoint_label": label,
                    "node_index": i,
                    "node_id": node["node_id"],
                    "timestamp": node["timestamp"],
                    "gold_memory_state": copy.deepcopy(state),
                })

    if nodes:
        snapshots.append({
            "checkpoint_label": "StageA_End",
            "node_index": len(nodes) - 1,
            "node_id": nodes[-1]["node_id"],
            "timestamp": nodes[-1]["timestamp"],
            "gold_memory_state": copy.deepcopy(state),
        })
    return enriched, state, snapshots
