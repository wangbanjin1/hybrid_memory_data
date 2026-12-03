"""Architecture-agnostic objective fact ledger & zero-leakage memory state machine (V3.1)."""

from __future__ import annotations

import copy
from datetime import datetime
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
    "chitchat_clue_dialogue",
    "clarify_learn",
    "alias_dialogue",
    "dual_source_conflict_dialogue",
    "overrule_procedural_dialogue",
}

EVIDENCE_RANK = {
    "corrections": 4,
    "dialogue_and_ticket": 3,
    "dialogue_explicit": 2,
    "ticket_accumulated": 1,
}

DEFAULT_FREQUENCY_BANDS: dict[str, list[int]] = {
    "cold_start": [0, 0],
    "weak_confirm": [1, 2],
    "high_freq_fastpath": [4, 6],
}


def classify_frequency_band(
    count: int,
    frequency_bands: dict[str, list[int]] | None = None,
) -> str:
    """Map objective prior occurrence count to interaction frequency band."""
    bands = frequency_bands or DEFAULT_FREQUENCY_BANDS
    if count <= 0:
        return "cold_start"
    wc_hi = int(bands.get("weak_confirm", [1, 2])[1])
    hf_lo = int(bands.get("high_freq_fastpath", [4, 6])[0])
    if count <= wc_hi:
        return "weak_confirm"
    if count >= hf_lo:
        return "high_freq_fastpath"
    return "moderate_confirm"


def init_cold_memory_state() -> dict[str, Any]:
    """Cold-start empty architecture-agnostic fact ledger."""
    return {
        "episodic_memory": [],
        "cell_venue_bindings": {},
        "node_truth_labels": {},
        "semantic_memory": {
            "preferences": {},
            "negative_preferences": {},
            "expressions": {},
            "superseded": [],
            "conflict_log": [],
        },
        "procedural_memory": [],
    }


def _parse_ts(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")


def _merge_cell_prefs_into_venue(
    state: dict[str, Any],
    cell_id: str,
    venue: str,
    frequency_bands: dict[str, list[int]],
) -> list[dict[str, Any]]:
    """Eliminate split duplicate keys by merging `cell:<cid>` entries into bound venue scope."""
    events: list[dict[str, Any]] = []
    prefs = state["semantic_memory"]["preferences"]
    suffix = f"|cell:{cell_id}"
    for old_key in [k for k in list(prefs.keys()) if k.endswith(suffix)]:
        old_entry = prefs.pop(old_key)
        app, sub = old_entry["app"], old_entry["sub_service"]
        # Prefer merging into an active TTL branch on this venue if present, else `场所_<venue>`
        ttl_key = f"{app}|{sub}|临时外出_{venue}"
        venue_key = ttl_key if ttl_key in prefs else f"{app}|{sub}|场所_{venue}"
        if venue_key in prefs:
            dst = prefs[venue_key]
            for ep in old_entry["source_episodes"]:
                if ep not in dst["source_episodes"]:
                    dst["source_episodes"].append(ep)
            dst["occurrence_count"] = len(dst["source_episodes"])
            dst["count"] = dst["occurrence_count"]
            dst["frequency_band"] = classify_frequency_band(dst["occurrence_count"], frequency_bands)
            dst["first_seen"] = min(dst["first_seen"], old_entry["first_seen"])
            dst["last_seen"] = max(dst["last_seen"], old_entry["last_seen"])
            if dst["source_channel"] != old_entry["source_channel"]:
                dst["source_channel"] = "dialogue_and_ticket"
        else:
            old_entry["key"] = venue_key
            old_entry["scope"] = venue_key.split("|", 2)[2]
            prefs[venue_key] = old_entry
        events.append({"op": "MERGE_CELL_PREF_TO_VENUE", "from": old_key, "to": venue_key})
    return events


def _try_bind_cell_venue(
    state: dict[str, Any],
    node: dict[str, Any],
    frequency_bands: dict[str, list[int]],
) -> list[dict[str, Any]]:
    """Bind cell_id <-> venue ONLY when same-app dialogue & ticket have overlapping execution time."""
    events: list[dict[str, Any]] = []
    carrier = node["carrier"]
    app = node.get("app")
    if not app:
        return events
    node_occ = _parse_ts(node.get("occurred_at", node["timestamp"]))

    for ep in reversed(state["episodic_memory"][-12:]):
        if ep.get("app") != app or not ep.get("executed", True):
            continue
        if ep["carrier"] == carrier:
            continue
        ep_occ = _parse_ts(ep.get("occurred_at", ep["mentioned_at"]))
        gap_min = abs((node_occ - ep_occ).total_seconds()) / 60.0
        if gap_min > 45.0:
            continue
        cell_id = node.get("cell_id") if carrier == "ticket" else ep.get("cell_id")
        venue = node.get("venue") if carrier == "dialogue" else ep.get("venue")
        if cell_id and venue:
            bindings = state["cell_venue_bindings"]
            prev = bindings.get(cell_id)
            ev_ids = list(prev["evidence_node_ids"]) if prev else []
            for nid in (ep["ep_id"], node["node_id"]):
                if nid not in ev_ids:
                    ev_ids.append(nid)
            bindings[cell_id] = {
                "cell_id": cell_id,
                "venue": venue,
                "bound_at": node["timestamp"],
                "cooccurrence_count": (prev["cooccurrence_count"] + 1) if prev else 1,
                "evidence_node_ids": ev_ids,
            }
            events.append({"op": "BIND_CELL_VENUE", "cell_id": cell_id, "venue": venue, "ts": node["timestamp"]})
            events.extend(_merge_cell_prefs_into_venue(state, cell_id, venue, frequency_bands))
            break
    return events


def _resolve_leak_free_scope(state: dict[str, Any], node: dict[str, Any]) -> str:
    """Ensure pure ticket nodes never expose an unbound venue name, and merge into active TTL branch if bound."""
    raw_scope = str(node.get("scope") or "global")
    if node["carrier"] != "ticket":
        return raw_scope
    cell_id = node.get("cell_id")
    if raw_scope in ("晚间固定娱乐", "global", "noise"):
        return raw_scope
    if cell_id and cell_id in state["cell_venue_bindings"]:
        venue = state["cell_venue_bindings"][cell_id]["venue"]
        app, sub = node.get("app"), node.get("sub_service", "默认业务")
        ttl_key = f"{app}|{sub}|临时外出_{venue}"
        if ttl_key in state["semantic_memory"]["preferences"]:
            return f"临时外出_{venue}"
        return f"场所_{venue}"
    return f"cell:{cell_id}" if cell_id else "global"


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
    frequency_bands: dict[str, list[int]],
    ttl_days: int | None = None,
    expires_at: str | None = None,
    cell_id: str | None = None,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    prefs = state["semantic_memory"]["preferences"]
    key = f"{app}|{sub_service}|{scope}"
    hf_lo = int(frequency_bands.get("high_freq_fastpath", [4, 6])[0])

    # If a cell-keyed preference already exists for this app and cell is now bound to venue scope, migrate cleanly.
    if cell_id and key not in prefs:
        cell_key = f"{app}|{sub_service}|cell:{cell_id}"
        if cell_key in prefs:
            migrated = prefs.pop(cell_key)
            migrated["key"] = key
            migrated["scope"] = scope
            prefs[key] = migrated

    if key in prefs:
        entry = prefs[key]
        if ep_id not in entry["source_episodes"]:
            entry["source_episodes"].append(ep_id)
        entry["occurrence_count"] = len(entry["source_episodes"])
        entry["count"] = entry["occurrence_count"]
        entry["frequency_band"] = classify_frequency_band(entry["occurrence_count"], frequency_bands)
        entry["last_seen"] = ts
        if entry["source_channel"] != source_channel:
            entry["source_channel"] = "dialogue_and_ticket"
        if explicit and kpi:
            entry["kpi"] = copy.deepcopy(kpi)
        if entry["status"] == "candidate" and (explicit or entry["occurrence_count"] >= hf_lo):
            entry["status"] = "active"
            events.append({
                "op": "PROMOTE_HIGH_FREQ_HABIT",
                "key": key,
                "occurrence_count": entry["occurrence_count"],
                "frequency_band": entry["frequency_band"],
                "ts": ts,
            })
        else:
            events.append({
                "op": "REINFORCE_EVIDENCE",
                "key": key,
                "occurrence_count": entry["occurrence_count"],
                "frequency_band": entry["frequency_band"],
                "ts": ts,
            })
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
        "occurrence_count": 1,
        "count": 1,
        "frequency_band": classify_frequency_band(1, frequency_bands),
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
) -> list[dict[str, Any]]:
    """Pure data-driven migration: when a new app in same scope hits high_freq_fastpath after old app went silent."""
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
    frequency_bands: dict[str, list[int]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Deterministic transition from one Stage A event node to updated fact ledger state."""
    bands = frequency_bands or DEFAULT_FREQUENCY_BANDS
    new_state = copy.deepcopy(state)
    ts = node["timestamp"]
    ep_id = node["node_id"]
    role = node["role"]
    carrier = node["carrier"]
    events: list[dict[str, Any]] = _expire_ttl_rules(new_state, ts)

    if role in NOISE_ROLES:
        new_state["node_truth_labels"][ep_id] = {
            "role": role,
            "valid_for_memory": False,
            "carrier": carrier,
            "timestamp": ts,
        }
        if role == "hypothetical_consult":
            new_state["episodic_memory"].append({
                "ep_id": ep_id,
                "occurred_at": node.get("occurred_at", ts),
                "mentioned_at": ts,
                "carrier": carrier,
                "executed": False,
                "run_status": "not_executed_consult",
                "app": node.get("app"),
                "sub_service": node.get("sub_service"),
                "kpi": copy.deepcopy(node.get("kpi")),
            })
        events.append({"op": "IGNORE_NOISE", "role": role, "ts": ts})
        return new_state, events

    # Bind cell_id <-> venue purely via co-occurring same-app dialogue & ticket before resolving scope.
    events.extend(_try_bind_cell_venue(new_state, node, bands))
    resolved_scope = _resolve_leak_free_scope(new_state, node)

    new_state["node_truth_labels"][ep_id] = {
        "role": role,
        "valid_for_memory": not bool(node.get("passive_degradation")),
        "carrier": carrier,
        "scope": resolved_scope,
        "timestamp": ts,
    }

    new_state["episodic_memory"].append({
        "ep_id": ep_id,
        "occurred_at": node.get("occurred_at", ts),
        "mentioned_at": ts,
        "carrier": carrier,
        "executed": node.get("executed", True),
        "run_status": node.get("run_status", "smooth"),
        "app": node.get("app"),
        "sub_service": node.get("sub_service"),
        "scope": resolved_scope,
        "kpi": copy.deepcopy(node.get("kpi")),
        "cell_id": node.get("cell_id") if carrier == "ticket" else None,
        "venue": node.get("venue") if carrier == "dialogue" else None,
    })

    if node.get("passive_degradation"):
        events.append({"op": "RECORD_PASSIVE_DEGRADATION_ONLY", "ep_id": ep_id, "ts": ts})
        return new_state, events

    app = node.get("app")
    sub_svc = node.get("sub_service", "默认业务")
    kpi = node.get("kpi") or {}
    bound_cell = node.get("cell_id")
    if carrier == "dialogue" and node.get("venue"):
        for cid, b_info in new_state["cell_venue_bindings"].items():
            if b_info["venue"] == node["venue"]:
                bound_cell = cid
                break

    if role == "alias_dialogue" and node.get("private_alias"):
        alias = node["private_alias"]
        new_state["semantic_memory"]["expressions"][alias] = {
            "alias": alias,
            "target_app": app,
            "target_sub_service": sub_svc,
            "scope": resolved_scope,
            "t_valid": ts,
            "source_episodes": [ep_id],
        }
        events.append({"op": "UPSERT_EXPRESSION", "alias": alias, "target": f"{app}|{sub_svc}", "ts": ts})

    if role == "negative_preference" and app:
        neg_key = f"NEG|{app}|{sub_svc}|{resolved_scope}"
        new_state["semantic_memory"]["negative_preferences"][neg_key] = {
            "key": neg_key,
            "app": app,
            "sub_service": sub_svc,
            "scope": resolved_scope,
            "polarity": -1,
            "reason": node.get("neg_reason", "用户明确排斥或禁止自动保障"),
            "t_valid": ts,
            "source_episodes": [ep_id],
        }
        events.append({"op": "SET_NEGATIVE_PREF", "key": neg_key, "ts": ts})
    elif role == "branch_start" and app:
        events.extend(_upsert_preference(
            new_state, app, sub_svc, resolved_scope, kpi, ep_id, ts,
            source_channel="dialogue_explicit",
            explicit=True,
            frequency_bands=bands,
            ttl_days=node.get("ttl_days"),
            expires_at=node.get("expires_at"),
            cell_id=bound_cell,
        ))
    elif role == "explicit_supersede":
        target_scope = node.get("supersede_scope", resolved_scope)
        events.extend(_supersede_scope_active(new_state, target_scope, None, ts, ep_id, "explicit_supersede"))
    elif role == "explicit_correction" and app:
        new_key = f"{app}|{sub_svc}|{resolved_scope}"
        events.extend(_supersede_scope_active(new_state, resolved_scope, new_key, ts, ep_id, "explicit_correction"))
        events.extend(_upsert_preference(
            new_state, app, sub_svc, resolved_scope, kpi, ep_id, ts,
            source_channel="corrections",
            explicit=True,
            frequency_bands=bands,
            cell_id=bound_cell,
        ))
    elif role == "dual_source_conflict_dialogue" and app:
        new_key = f"{app}|{sub_svc}|{resolved_scope}"
        existing = new_state["semantic_memory"]["preferences"].get(new_key)
        if existing and existing.get("status") == "active":
            new_state["semantic_memory"]["conflict_log"].append({
                "key": new_key,
                "ts": ts,
                "existing_source": existing["source_channel"],
                "existing_kpi": copy.deepcopy(existing["kpi"]),
                "incoming_source": "corrections",
                "incoming_kpi": copy.deepcopy(kpi),
                "resolution": "explicit_dialogue_overrides_historical",
                "ep_id": ep_id,
            })
            existing["kpi"] = copy.deepcopy(kpi)
            existing["source_channel"] = "corrections"
            existing["last_seen"] = ts
            if ep_id not in existing["source_episodes"]:
                existing["source_episodes"].append(ep_id)
            existing["occurrence_count"] = len(existing["source_episodes"])
            existing["count"] = existing["occurrence_count"]
            existing["frequency_band"] = classify_frequency_band(existing["occurrence_count"], bands)
            events.append({"op": "RESOLVE_DUAL_SOURCE_CONFLICT", "key": new_key, "ts": ts})
        else:
            events.extend(_upsert_preference(
                new_state, app, sub_svc, resolved_scope, kpi, ep_id, ts,
                source_channel="corrections",
                explicit=True,
                frequency_bands=bands,
                cell_id=bound_cell,
            ))
    elif role == "overrule_procedural_dialogue":
        inv = node.get("invalidate_procedural") or {}
        target_sid = inv.get("strategy_id")
        if target_sid:
            for old_proc in new_state["procedural_memory"]:
                if old_proc["strategy_id"] == target_sid:
                    old_proc["status"] = "invalidated"
                    old_proc["invalidated_at"] = ts
                    old_proc["invalidated_by"] = ep_id
                    old_proc["invalidated_reason"] = inv.get("reason", "用户明确反馈作废，禁止重放")
            events.append({"op": "INVALIDATE_PROCEDURAL_STRATEGY", "strategy_id": target_sid, "ts": ts})
    elif app and role not in ("clarify_learn",):
        src = "ticket_accumulated" if carrier == "ticket" else "dialogue_explicit"
        events.extend(_upsert_preference(
            new_state, app, sub_svc, resolved_scope, kpi, ep_id, ts,
            source_channel=src,
            explicit=(carrier == "dialogue"),
            frequency_bands=bands,
            cell_id=bound_cell,
        ))
        new_key = f"{app}|{sub_svc}|{resolved_scope}"
        events.extend(_check_data_driven_implicit_migration(new_state, new_key, resolved_scope, ts))

    lessons_to_add: list[dict[str, Any]] = []
    if node.get("procedural_lesson"):
        lessons_to_add.append(node["procedural_lesson"])
    if node.get("procedural_lessons"):
        lessons_to_add.extend(node["procedural_lessons"])
    for raw_lesson in lessons_to_add:
        lesson = copy.deepcopy(raw_lesson)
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
    frequency_bands: dict[str, list[int]] | None = None,
    checkpoint_indices: dict[str, int] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    """Stream all Stage A nodes from cold start and capture requested checkpoints."""
    bands = frequency_bands or DEFAULT_FREQUENCY_BANDS
    state = init_cold_memory_state()
    enriched: list[dict[str, Any]] = []
    snapshots: list[dict[str, Any]] = []
    idx_to_labels: dict[int, list[str]] = {}
    for label, idx in (checkpoint_indices or {}).items():
        idx_to_labels.setdefault(idx, []).append(label)

    for i, node in enumerate(nodes):
        after, evs = apply_node_to_memory(state, node, frequency_bands=bands)
        n_out = copy.deepcopy(node)
        n_out["resolved_scope"] = after["node_truth_labels"].get(node["node_id"], {}).get("scope")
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


def validate_memory_invariants(
    snapshots: list[dict[str, Any]],
    events: list[dict[str, Any]],
    venues: set[str],
) -> list[str]:
    """Assert Gold-First memory ledger invariants across all multi-point snapshots."""
    errors: list[str] = []
    first_venue_ts: dict[str, str] = {}
    for e in events:
        if e["carrier"] == "dialogue" and e.get("venue"):
            v = e["venue"]
            if v not in first_venue_ts:
                first_venue_ts[v] = e["timestamp"]

    snap_by_label = {s["checkpoint_label"]: s for s in snapshots}
    for ck in snapshots:
        lbl = ck["checkpoint_label"]
        st = ck["gold_memory_state"]
        ts = ck["timestamp"]
        prefs = st["semantic_memory"]["preferences"]
        bindings = st.get("cell_venue_bindings") or {}

        # Invariant 1: Zero split duplicate keys once cell <-> venue is bound.
        for cid, binfo in bindings.items():
            venue = binfo["venue"]
            for k in prefs:
                if k.endswith(f"|cell:{cid}"):
                    errors.append(f"MEM_SPLIT_DUPLICATE_KEY:{lbl}:{k} (already bound to {venue})")

        # Invariant 2: Zero future venue leakage before first dialogue mentioning that venue.
        for k in prefs:
            for v in venues:
                if v and v in k and (v not in first_venue_ts or ts < first_venue_ts[v]):
                    errors.append(f"MEM_FUTURE_VENUE_LEAK:{lbl}:{k}@{ts}<{first_venue_ts.get(v)}")

    # Invariant 3: TTL lifecycle closure (active in During_TTL, expired & zero leftover in After_TTL).
    if "During_TTL" in snap_by_label:
        d_prefs = snap_by_label["During_TTL"]["gold_memory_state"]["semantic_memory"]["preferences"]
        if not any(p.get("expires_at") for p in d_prefs.values()):
            errors.append("MEM_TTL_MISSING_IN_DURING_TTL")
    if "After_TTL" in snap_by_label:
        a_sem = snap_by_label["After_TTL"]["gold_memory_state"]["semantic_memory"]
        if any(p.get("expires_at") for p in a_sem["preferences"].values()):
            errors.append("MEM_TTL_NOT_EXPIRED_IN_AFTER_TTL")
        if not any(s.get("status") == "expired" for s in a_sem["superseded"]):
            errors.append("MEM_TTL_MISSING_EXPIRED_RECORD")

    # Invariant 4: Implicit migration promoted cleanly.
    if "Migration_Promoted" in snap_by_label:
        m_sem = snap_by_label["Migration_Promoted"]["gold_memory_state"]["semantic_memory"]
        if not any(s.get("superseded_reason") == "data_driven_implicit_migration" for s in m_sem["superseded"]):
            errors.append("MEM_MIGRATION_NOT_SUPERSEDED")
    return errors
