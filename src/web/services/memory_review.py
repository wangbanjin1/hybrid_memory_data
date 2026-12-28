"""逐会话记忆审阅。只从会话输入允许的历史重建，不读取故事末尾的快照。"""
from datetime import datetime, timedelta


def _writes(event):
    expected = event.get("预期记忆变化") or {}
    final = (event.get("参考动作") or [{}])[-1]
    return expected.get("应写入") or final.get("记忆写入") or {}


def _snapshot(events, history, point, early, raw):
    now = datetime.fromisoformat(point["发生时刻"])
    visible = []
    for row in history:
        uid = row["编号"]
        event = events.get(uid)
        if not event or uid == point["编号"] or event.get("执行方式") == "阶段快照":
            continue
        at = max(datetime.fromisoformat(x["可见时刻"]) for x in (event, row))
        if at <= now:
            visible.append((at, event))
    visible.sort(key=lambda pair: pair[0])
    state, base, ttl = {}, {}, {}
    expired = []
    def discard(key):
        state.pop(key, None)
        base.pop(key, None)
        ttl.pop(key, None)

    def expire(at):
        for key, end in tuple(ttl.items()):
            if at > end:
                del ttl[key]
                if key in base:
                    state[key] = base[key]
                else:
                    state.pop(key, None)
                expired.append(key)

    def apply(event):
        source = raw.get(event["编号"], {})
        writes = dict(_writes(event))
        for op in source.get("memory_events") or []:
            if op["op"] in ("ADD_PROCEDURAL_STRATEGY", "INVALIDATE_PROCEDURAL_STRATEGY"):
                writes.pop(op["op"], None)
                if op["op"] == "INVALIDATE_PROCEDURAL_STRATEGY":
                    discard(op["strategy_id"])
                else:
                    writes[op["strategy_id"]] = op
            elif op["op"] == "IMPLICIT_MIGRATION_SUPERSEDE":
                discard(op["old_key"])
                writes[op["new_key"]] = op
            elif op["op"] == "EXPIRE_TTL_PREF" and op["key"] not in ttl:
                if op["key"] in state:
                    discard(op["key"])
                    expired.append(op["key"])
            elif op["op"] == "BIND_CELL_VENUE":
                writes["基站|" + op["cell_id"]] = op
            elif op["op"] == "MERGE_CELL_PREF_TO_VENUE":
                discard(op["from"])
                writes.setdefault(op["to"], op)
        for key, value in writes.items():
            end = event.get("临时有效期至")
            if isinstance(value, dict) and value.get("op") == "SET_ACTIVE_PREF" and source.get("ttl_days"):
                end = (datetime.fromisoformat(source["timestamp"]) +
                       timedelta(days=source["ttl_days"])).isoformat()
            item = {"来源": event["编号"], "值": value}
            if end:
                ttl[key] = datetime.fromisoformat(end)
                item["有效期至"] = end
            else:
                ttl.pop(key, None)
                base[key] = item
            state[key] = item

    for at, event in visible:
        expire(at)
        apply(event)
    expire(now)
    before = state.copy()
    ids = [ev["编号"] for _, ev in visible]
    exp = point.get("预期记忆变化") or {}
    refs = list(dict.fromkeys(i for a in point.get("参考动作", []) for i in a.get("引用证据", [])))
    if not early:
        apply(point)
    return dict(
        可见记录=ids, 会话前=before, 会话后=state if not early else None,
        应召回=None if early else refs, 不应引用=None if early else point.get("禁用证据", []),
        新增=[] if early else [k for k in state if k not in before],
        更新=[] if early else [k for k in state if k in before and state[k] != before[k]],
        删除=[] if early else [k for k in before if k not in state],
        禁止写入=[] if early else exp.get("禁止写入键", []),
        期间到期=expired, 应恢复={} if early else exp.get("回退后应生效", {}),
    )


def memory_review(stream, inputs, history_events=()):
    events = {e["编号"]: e for e in stream["events"]}
    raw = {e["node_id"]: e for e in history_events}
    review = {}
    for row in inputs:
        point = events.get(row["会话"])
        if not point:
            continue
        stages = row.get("分阶段历史") or {"连续会话": row["可见历史"]}
        review[row["会话"]] = {
            name: _snapshot(events, history, point, name not in ("StageA_End", "连续会话"), raw)
            for name, history in stages.items()
        }
    return review
