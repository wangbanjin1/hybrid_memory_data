"""Telecom multi-capability task graph (capability_plan / DAG) builder and validator.

Reserved extension interface for multi-domain telecom orchestration while providing full
first-class support for network assurance single, concurrent-parallel, and
cross-time/cross-venue independent multi-intent decomposition.
"""

from __future__ import annotations

import copy
from collections import deque
from typing import Any

ALLOWED_EXECUTION_MODES: set[str] = {
    "single",
    "parallel",
    "independent",
    "sequential",
    "conditional",
}


def _build_network_assurance_step(
    step_id: str,
    intent: dict[str, Any],
    execution_mode: str,
    depends_on: list[str] | None = None,
    condition: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "app": intent.get("app"),
        "business_id": intent.get("business_id"),
        "sub_service": intent.get("sub_service"),
        "start_time": intent.get("start_time"),
        "end_time": intent.get("end_time"),
        "duration_min": intent.get("duration_min"),
        "kqi": copy.deepcopy(intent.get("kqi")),
    }
    if intent.get("target_date"):
        params["target_date"] = intent["target_date"]
    if intent.get("venue"):
        params["venue"] = intent["venue"]
    if intent.get("expected_strategy_applied"):
        params["expected_strategy_applied"] = intent["expected_strategy_applied"]

    return {
        "step_id": step_id,
        "domain": "network_assurance",
        "capability_id": "network_assurance.experience_assurance",
        "execution_mode": execution_mode,
        "depends_on": list(depends_on or []),
        "condition": condition,
        "params": params,
    }


def build_capability_plan_from_gold(
    gold_intent: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Convert a Stage B gold_intent_template into a normalized capability_plan DAG."""
    if not isinstance(gold_intent, dict):
        return None

    multi = gold_intent.get("multi_intents")
    if isinstance(multi, list) and multi:
        relation = str(gold_intent.get("multi_intent_relation") or "concurrent_parallel")
        is_indep = relation == "independent_non_concurrent"
        mode = "independent" if is_indep else "parallel"
        steps: list[dict[str, Any]] = []
        for idx, sub in enumerate(multi, 1):
            merged = dict(sub)
            for k in ("start_time", "end_time", "duration_min", "target_date"):
                if merged.get(k) is None and gold_intent.get(k) is not None:
                    merged[k] = gold_intent[k]
            steps.append(_build_network_assurance_step(f"step_{idx}", merged, mode))
        return {
            "schema_version": "1.0",
            "plan_type": relation,
            "execution_mode": mode,
            "domains_involved": sorted({s["domain"] for s in steps}),
            "steps": steps,
        }

    step = _build_network_assurance_step("step_1", gold_intent, "single")
    return {
        "schema_version": "1.0",
        "plan_type": "single_capability",
        "execution_mode": "single",
        "domains_involved": [step["domain"]],
        "steps": [step],
    }


def validate_capability_plan(
    plan: dict[str, Any] | None,
    capability_registry: dict[str, Any] | None = None,
) -> list[str]:
    """Validate DAG acyclicity, dependency references, execution modes, and registry whitelist."""
    if plan is None:
        return []
    errors: list[str] = []
    if not isinstance(plan, dict):
        return ["CAP_PLAN_NOT_DICT"]

    steps = plan.get("steps")
    if not isinstance(steps, list) or not steps:
        return ["CAP_PLAN_EMPTY_STEPS"]

    domains_cfg = (capability_registry or {}).get("domains") or {}
    step_ids: list[str] = []
    seen_ids: set[str] = set()
    for idx, st in enumerate(steps):
        if not isinstance(st, dict):
            errors.append(f"CAP_STEP_NOT_DICT:{idx}")
            continue
        sid = str(st.get("step_id") or "").strip()
        if not sid:
            errors.append(f"CAP_STEP_MISSING_ID:{idx}")
            continue
        if sid in seen_ids:
            errors.append(f"CAP_STEP_DUPLICATE_ID:{sid}")
            continue
        seen_ids.add(sid)
        step_ids.append(sid)

        emode = st.get("execution_mode")
        if emode not in ALLOWED_EXECUTION_MODES:
            errors.append(f"CAP_STEP_INVALID_EXEC_MODE:{sid}:{emode}")

        domain = str(st.get("domain") or "")
        cap_id = str(st.get("capability_id") or "")
        if not domain or not cap_id:
            errors.append(f"CAP_STEP_MISSING_DOMAIN_OR_CAP:{sid}")
        elif domains_cfg:
            dom_spec = domains_cfg.get(domain)
            if not dom_spec:
                errors.append(f"CAP_STEP_UNKNOWN_DOMAIN:{sid}:{domain}")
            else:
                known_caps = set((dom_spec.get("capabilities") or {}).keys())
                if cap_id not in known_caps:
                    errors.append(f"CAP_STEP_UNKNOWN_CAPABILITY:{sid}:{cap_id}")

    # Dependency existence & Kahn's topological sort cycle detection
    indeg: dict[str, int] = {sid: 0 for sid in step_ids}
    adj: dict[str, list[str]] = {sid: [] for sid in step_ids}
    for st in steps:
        if not isinstance(st, dict):
            continue
        sid = str(st.get("step_id") or "").strip()
        if sid not in seen_ids:
            continue
        deps = st.get("depends_on") or []
        if not isinstance(deps, list):
            errors.append(f"CAP_STEP_INVALID_DEPENDS_ON:{sid}")
            continue
        for dep in deps:
            if dep == sid:
                errors.append(f"CAP_STEP_SELF_DEPENDENCY:{sid}")
            elif dep not in seen_ids:
                errors.append(f"CAP_STEP_MISSING_DEPENDENCY:{sid}->{dep}")
            else:
                adj[dep].append(sid)
                indeg[sid] += 1

    queue = deque([sid for sid, d in indeg.items() if d == 0])
    visited = 0
    while queue:
        u = queue.popleft()
        visited += 1
        for v in adj[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)
    if visited != len(step_ids):
        errors.append("CAP_PLAN_CYCLE_DETECTED")
    return errors
