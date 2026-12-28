"""Evidence-backed, separately scored history checks. Never mutate the dialogue tasks."""
from datetime import datetime
import re

FACT = "M1_EVENT_FACT"
ALIAS = "M1_ALIAS_BIND"
PERIOD = "M1_PERIODIC"


def score_history_check(check, state):
    """Score one memory snapshot, refusing ambiguous or incomplete answers."""
    semantic = state.get("semantic_memory") or {}
    expected = check["expected"]
    if check["task_id"] == FACT:
        records = state.get("episodic_memory", [])
        keys = ("ep_id",)
    elif check["task_id"] == ALIAS:
        records = (semantic.get("expressions") or {}).values()
        keys = ("alias",)
    elif check["task_id"] == PERIOD:
        records = (semantic.get("subtypes") or {}).get("periodic_time_preferences", [])
        keys = ("app", "sub_service", "scope", "pattern")
    else:
        raise ValueError("未知历史核查任务")
    matches = [x for x in records if all(x.get(k) == expected[k] for k in keys)]
    if len(matches) != 1:
        return False
    answer = matches[0]
    return all(type(answer.get(k)) is type(v) and answer[k] == v for k, v in expected.items())


def _tickets(events, stream, uid):
    for e in events:
        if e.get("carrier") != "ticket" or e.get("run_status") != "smooth":
            continue
        source = stream.get(e["node_id"], {})
        ticket = source.get("内容") or {}
        if not source.get("单据") or not isinstance(ticket, dict) or ticket.get("execution_result") != "成功":
            continue
        fields = {"app_id": "app", "sub_service": "sub_service", "cell_id": "cell_id",
                  "start_time": "occurred_at", "uploaded_at": "uploaded_at", "end_time": "ended_at"}
        if ticket.get("gpsi") != uid or not all(
            ticket.get(k) and ticket[k] == e.get(v) for k, v in fields.items()
        ):
            continue
        if e["occurred_at"] < e["ended_at"] < e["uploaded_at"] == source.get("可见时刻"):
            yield e


def _candidates(events, stream, gold, uid):
    tickets = list(_tickets(events, stream, uid))
    for e in tickets:
        expected = {k: e[k] for k in ("app", "sub_service", "cell_id", "occurred_at", "run_status")}
        expected.update(ep_id=e["node_id"], executed=True)
        yield FACT, [e["node_id"]], expected, f"{e['occurred_at']} · {stream[e['node_id']]['应用']} · {e['sub_service']} · 运行顺畅"

    for e in events:
        if e.get("role") != "alias_dialogue" or e.get("carrier") != "dialogue":
            continue
        node = e["node_id"]
        source = stream.get(node, {})
        spec = e.get("dialogue_spec") or {}
        alias, name = spec.get("private_alias"), spec.get("app_cn")
        turns = [t["内容"] for t in source.get("参考对话", []) if t.get("角色") == "User"]
        if not (alias and name and e.get("scope") and e.get("sub_service") and e.get("app")
                and source.get("应用") == name and len(turns) >= 2 and alias in turns[0]
                and name in turns[-1] and any(x in turns[-1] for x in ("就是", "指的", "指的是", "以后", "是指"))
                and e.get("venue") and e["scope"] == "场所_" + e["venue"]
                and e["venue"] in "".join(turns)):
            continue
        if not any(o.get("op") == "UPSERT_EXPRESSION" and o.get("alias") == alias
                   and o.get("target") == e["app"] + "|" + e["sub_service"] for o in e["memory_events"]):
            continue
        expected = dict(alias=alias, target_app=e["app"], target_sub_service=e["sub_service"], scope=e["scope"])
        if node in gold.get("semantic_memory", {}).get("expressions", {}).get(alias, {}).get("source_episodes", []):
            yield ALIAS, [node], expected, f"在{e['venue']}，{alias}指{name}的{e['sub_service']}业务"

    for p in gold.get("semantic_memory", {}).get("subtypes", {}).get("periodic_time_preferences", []):
        if p.get("pattern") != "工作日固定时段" or p.get("t_invalid") or not p.get("t_valid"):
            continue
        jitter = re.search(r"±(\d+)分钟", p.get("jitter_note", ""))
        count = p.get("occurrence_count")
        if not jitter or not isinstance(count, int) or count < 3 or not p.get("duration_min"):
            continue
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d", p.get("window", "")):
            continue
        start, end = [datetime.strptime(x, "%H:%M") for x in p["window"].split("-")]
        if (end - start).total_seconds() != 60 * p["duration_min"]:
            continue
        days = {}
        for e in tickets:
            when = datetime.fromisoformat(e["occurred_at"])
            binding = gold.get("cell_venue_bindings", {}).get(e["cell_id"], {})
            if (e["app"] == p.get("app") and e["sub_service"] == p.get("sub_service")
                    and binding.get("venue") and "场所_" + binding["venue"] == p.get("scope")
                    and binding.get("bound_at") and binding["bound_at"] <= e["occurred_at"] and when.weekday() < 5
                    and e["occurred_at"] >= p["t_valid"]
                    and (datetime.fromisoformat(e["ended_at"]) - when).total_seconds() == 60 * p["duration_min"]
                    and abs((when.hour-start.hour)*60 + when.minute-start.minute) <= int(jitter[1])):
                days.setdefault(when.date(), e["node_id"])
        if len(days) >= count:
            ids = list(days.values())[:count]
            expected = {k: p[k] for k in ("app", "sub_service", "scope", "pattern", "window", "occurrence_count")}
            yield PERIOD, ids, expected, f"{stream[ids[0]]['应用']} · {p['sub_service']} · {count} 个不同工作日 · {p['window']}（±{jitter[1]}分钟）"


def history_checks(sample):
    """At most one validated check per story and task, anchored to a replayed session."""
    uid = sample.get("persona_id")
    dynamic = sample.get("dynamic_stream") or {}
    if not uid or dynamic.get("story_id") != uid:
        return []
    events = sample.get("stage_a_events") or []
    raw = dynamic.get("events") or []
    stream = {e["编号"]: e for e in raw}
    if len(stream) != len(raw) or len({x["node_id"] for x in events}) != len(events):
        return []
    replayed = {x["事件"] for x in dynamic.get("session_checks", []) if x.get("连续联合") and x.get("独立只读")}
    gold = sample.get("final_gold_memory_state") or {}
    checks = {}
    for task, ids, expected, label in _candidates(events, stream, gold, uid):
        if task in checks:
            continue
        case = next((c for c in sample.get("stage_b_eval_cases", [])
                     if c.get("session_event_id") in replayed and c.get("persona_id") == uid
                     and dynamic["session_cases"].get(c["session_event_id"]) == c.get("case_id")
                     and set(ids) <= set(c.get("visible_history_ids", []))
                     and all(stream[n].get("可见时刻") and stream[n]["可见时刻"] <= c.get("query_timestamp", "") for n in ids)), None)
        if not case:
            continue
        check = dict(task_id=task, persona_id=uid, case_id=case["case_id"], checkpoint="StageA_End",
                     evidence_ids=ids, expected=expected, description=label)
        if score_history_check(check, gold):
            checks[task] = check
    return list(checks.values())
