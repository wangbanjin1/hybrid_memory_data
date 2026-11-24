"""Deterministic three-tier memory state machine aligned with Stage A & Table 3 (M1-M3)."""

from __future__ import annotations

import copy
from typing import Any

from src.v2.vocab import DEFAULT_N_MIN, NOISE_ROLES


def init_cold_memory_state() -> dict[str, Any]:
    """表 1 默认设定：所有用户从冷启动（历史记忆全空）起步。"""
    return {
        "episodic_memory": [],
        "semantic_memory": {
            "preferences": {},      # key: "{app}|{sub_service}|{scope}"
            "expressions": {},      # key: private alias -> canonical mapping
            "superseded": [],       # soft-invalidated history [t_valid, t_invalid)
        },
        "procedural_memory": [],    # 3-part reusable strategies with forbidden_boundary
    }


def _expire_ttl_rules(state: dict[str, Any], current_ts: str) -> None:
    """表 1 U8.3：到期临时规则自动置为失效并移入 superseded，回退常驻偏好。"""
    prefs = state["semantic_memory"]["preferences"]
    to_expire: list[str] = []
    for k, entry in prefs.items():
        exp_ts = entry.get("expires_at")
        if exp_ts and current_ts >= exp_ts and entry.get("status") == "active":
            to_expire.append(k)
    for k in to_expire:
        old = prefs.pop(k)
        old["status"] = "expired"
        old["t_invalid"] = old["expires_at"]
        state["semantic_memory"]["superseded"].append(old)


def _upsert_preference(
    state: dict[str, Any],
    app: str,
    sub_service: str,
    scope: str,
    kpi: dict[str, Any],
    ep_id: str,
    ts: str,
    source_channel: str,
    explicit: bool = False,
    ttl_days: int | None = None,
    expires_at: str | None = None,
    n_min: int = DEFAULT_N_MIN,
) -> list[dict[str, Any]]:
    """更新语义记忆偏好：满足 >= N_min 或显式声明才晋升为 active 长期偏好。"""
    events: list[dict[str, Any]] = []
    key = f"{app}|{sub_service}|{scope}"
    prefs = state["semantic_memory"]["preferences"]

    if key in prefs:
        entry = prefs[key]
        if ep_id not in entry["source_episodes"]:
            entry["source_episodes"].append(ep_id)
        entry["count"] = len(entry["source_episodes"])
        entry["last_seen"] = ts
        if explicit and kpi:
            entry["kpi"] = copy.deepcopy(kpi)
        if entry["status"] == "candidate" and (explicit or entry["count"] >= n_min):
            entry["status"] = "active"
            events.append({"op": "PROMOTE_TO_LONG_TERM", "key": key, "count": entry["count"], "ts": ts})
        else:
            events.append({"op": "REINFORCE_EVIDENCE", "key": key, "count": entry["count"], "ts": ts})
        return events

    # 检测同作用域下是否有旧的 active 主偏好需要软失效（显式迁移或隐式长期迁移时由调用方触发）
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
        "last_seen": ts,
    }
    events.append({"op": "UPSERT_CANDIDATE" if status == "candidate" else "SET_ACTIVE_PREF", "key": key, "ts": ts})
    return events


def apply_node_to_memory(
    state: dict[str, Any],
    node: dict[str, Any],
    n_min: int = DEFAULT_N_MIN,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """确定性状态转移：输入当前记忆状态与一个事件节点，输出更新后状态与标准事件日志。"""
    new_state = copy.deepcopy(state)
    ts = node["timestamp"]
    ep_id = node["node_id"]
    role = node["role"]
    carrier = node["carrier"]
    events: list[dict[str, Any]] = []

    # 1) 先检查临时规则是否自然到期（U8.3）
    _expire_ttl_rules(new_state, ts)

    # 2) 噪声节点：绝不污染语义记忆与程序记忆（U8.5 & M1 负向红线）
    if role in NOISE_ROLES:
        # 假设性咨询记入情景层但显式标 executed=False，供 M3/1.1 跳过未执行事件校验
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

    # 3) 有效节点写入情景记忆（含发生时间、提及时间、运行结果状态）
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
        "kpi": node.get("kpi"),
        "cell_id": node.get("cell_id") if carrier == "ticket" else None,
        "venue": node.get("venue") if carrier == "dialogue" else None,
    })

    # 4) 被动弱覆盖降质单据：记入情景层（供 3.3 避错），但严禁提炼入语义偏好（U7.1 & M1 负向②）
    if node.get("passive_degradation"):
        events.append({"op": "RECORD_PASSIVE_DEGRADATION_ONLY", "ep_id": ep_id, "ts": ts})
        return new_state, events

    # 5) 语义记忆更新（按角色分流）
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

    if role == "branch_start":
        events.extend(_upsert_preference(
            new_state, app, sub_svc, scope, kpi, ep_id, ts,
            source_channel="dialogue_explicit",
            explicit=True,
            ttl_days=node.get("ttl_days"),
            expires_at=node.get("expires_at"),
            n_min=n_min,
        ))
    elif role == "explicit_supersede":
        target_scope = node.get("supersede_scope")
        prefs = new_state["semantic_memory"]["preferences"]
        for k in list(prefs.keys()):
            if prefs[k]["scope"] == target_scope and prefs[k]["status"] == "active":
                old = prefs.pop(k)
                old["status"] = "superseded"
                old["t_invalid"] = ts
                old["source_episodes"].append(ep_id)
                new_state["semantic_memory"]["superseded"].append(old)
                events.append({"op": "SUPERSEDE_PREF", "key": k, "t_invalid": ts})
    elif role == "explicit_correction":
        # 显式永久变更：同作用域旧偏好软失效，新偏好立即置 active
        prefs = new_state["semantic_memory"]["preferences"]
        for k in list(prefs.keys()):
            if prefs[k]["scope"] == scope and prefs[k]["app"] == app and prefs[k]["status"] == "active":
                old = prefs.pop(k)
                old["status"] = "superseded"
                old["t_invalid"] = ts
                new_state["semantic_memory"]["superseded"].append(old)
        events.extend(_upsert_preference(
            new_state, app, sub_svc, scope, kpi, ep_id, ts,
            source_channel="dialogue_correction",
            explicit=True,
            n_min=n_min,
        ))
    elif app and role not in ("clarify_learn",):
        # 常规单据或对话证据累积（满足 >= N_min 自动晋升，且支持纯单据隐式长期迁移）
        events.extend(_upsert_preference(
            new_state, app, sub_svc, scope, kpi, ep_id, ts,
            source_channel=carrier,
            explicit=False,
            n_min=n_min,
        ))
        # 若新应用在同一作用域下已晋升为 active 且与旧主偏好不同，标记隐式迁移并软失效旧偏好
        new_key = f"{app}|{sub_svc}|{scope}"
        prefs = new_state["semantic_memory"]["preferences"]
        if node.get("implicit_migration") and prefs.get(new_key, {}).get("status") == "active":
            for k in list(prefs.keys()):
                if k != new_key and prefs[k]["scope"] == scope and prefs[k]["status"] == "active":
                    old = prefs.pop(k)
                    old["status"] = "superseded"
                    old["t_invalid"] = ts
                    new_state["semantic_memory"]["superseded"].append(old)
                    events.append({"op": "IMPLICIT_MIGRATION_SUPERSEDE", "old_key": k, "new_key": new_key, "ts": ts})

    # 6) 程序记忆沉淀（G3.2 & U9.1 & 表 3 3.1~3.3）
    if node.get("procedural_lesson"):
        lesson = copy.deepcopy(node["procedural_lesson"])
        lesson["created_at"] = ts
        lesson["source_episode"] = ep_id
        new_state["procedural_memory"].append(lesson)
        events.append({"op": "ADD_PROCEDURAL_STRATEGY", "strategy_id": lesson["strategy_id"], "ts": ts})

    return new_state, events
