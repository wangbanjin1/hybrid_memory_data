"""Build one scoped procedure and its evidence, using the planner's lifecycle."""
from datetime import timedelta

ROUTE = "F3_RESOURCE_ROUTE"
STOP = "F3_STOP_OLD"
PROCEDURES = (ROUTE, STOP)


def supports_procedure(task, f):
    if (f.get("交互模式") != "I1.3" or f.get("历史范围") != "已有"
            or f.get("业务数量") == "多业务" or f.get("输入形态") != "自然语言"
            or f.get("参数合法性") != "合法" or f.get("时间合法性") != "有效"
            or f.get("业务合法性") != "白名单内"):
        return False
    if task == STOP:
        return f.get("处理经验变更") == "停用" and f.get("处理经验类型") == "业务处置"
    return task == ROUTE and f.get("处理经验类型") == "资源查询" and not f.get("处理经验变更")


def lesson_for(tasks, uid):
    key = next((t["subtype_id"] for t in tasks if t.get("subtype_id") in PROCEDURES), None)
    if not key:
        return None
    if key == ROUTE:
        title = "按问题区分业务规则和个人权益"
        action = "通用能力查业务规则，个人可用档位查本人套餐"
        boundary = "只查与本次问题有关的来源，不额外查询"
    else:
        title = "提前准备保障"
        lead = (15, 30, 45)[sum(map(ord, uid)) % 3]
        action = f"每次把开始时间提前{lead}分钟，结束时间不变"
        boundary = "用户撤销后按本次时间办理，不再提前"
    return dict(exp_id=key, title=title, short_label=title, trigger_condition="同一应用与用途的保障请求",
                action=action, forbidden_boundary=boundary)


def procedure_events(exp, uid, cursor, app, sub, venue, kqi, rules, seq, build, tag):
    key = exp["exp_id"]
    sid = f"{key}_{uid}"
    name = rules.apps[app]["cn"]
    target = f"{name}的{sub}"
    lesson = dict(exp, strategy_id=sid, trigger_condition=target)
    def event(when, role, user, agent, required, extra):
        spec = dict(turn_count=2, app_cn=name, exp_id=key, exp_short_label=exp["short_label"],
                    user_spec=dict(goal=user, turn1_required_any=required, turn1_forbidden=["程序记忆"]),
                    agent_spec=dict(goal=agent))
        return tag(build(uid, seq(), when, role, venue, spec, exp["title"], app_id=app,
                         sub_service=sub, scope="经验_" + exp["title"], kqi=kqi, extra=extra),
                   "MOD_PROCEDURAL_LEARN")
    when = cursor + timedelta(days=1)
    if key == ROUTE:
        text = f"以后办{target}保障，问平台支持什么就只查业务规则，问我能用哪档就只查我的套餐。"
        reply = "好的，通用问题查业务规则，个人权益查您的套餐，只查相关的那一个。"
        required = ["套餐"]
    else:
        text = f"以后我办{target}保障时，{exp['action']}。"
        reply = "好的，记下了，" + exp["action"] + "。"
        required = ["提前"]
    learned = event(when, "clarify_learn", text, reply, required, dict(procedural_lesson=lesson))
    nodes = [learned]
    if key == STOP:
        when += timedelta(days=1)
        nodes.append(event(when, "overrule_procedural_dialogue",
                           f"之前{target}保障自动提前的约定取消，以后就用我当次说的时间。",
                           "已取消自动提前，以后按当次时间安排。", ["取消", "作废", "不再提前"],
                           dict(invalidate_procedural=dict(strategy_id=sid, reason="用户取消自动提前"))))
    return nodes, learned, dict(strategy_id=sid, exp=exp), when


def validate_procedure(row, case):
    """Reject missing, misbound or chronologically invalid evidence and incorrect routing."""
    key = case.get("task_id")
    if key not in PROCEDURES:
        return []
    gt = case.get("gold_intent_template") or {}
    sources = case.get("read_only_sources_needed") or []
    slots = case["probe_spec"]["explicit_slots"]
    sid = f"{key}_{row['persona_id']}"
    required = set(case["gold_evidence_node_ids"])
    banned = set(case["forbidden_evidence_node_ids"])
    nodes = row["stage_a_events"]
    learned = [e for e in nodes if (e.get("procedural_lesson") or {}).get("strategy_id") == sid]
    revoked = [e for e in nodes if (e.get("invalidate_procedural") or {}).get("strategy_id") == sid]
    states = [p for p in row["final_gold_memory_state"]["procedural_memory"] if p["strategy_id"] == sid]
    if len(learned) != 1 or len(states) != 1:
        return ["缺少唯一的原约定或记忆状态"]
    old = learned[0]
    if any(e.get("app") != gt.get("app") or e.get("sub_service") != gt.get("sub_service")
           or e["timestamp"] >= case["query_timestamp"] for e in learned + revoked):
        return ["约定与请求的业务或时间不一致"]
    def has_operation(event, op):
        return any(m.get("op") == op and m.get("strategy_id") == sid
                   for m in event.get("memory_events", []))
    if not has_operation(old, "ADD_PROCEDURAL_STRATEGY"):
        return ["原约定未写入程序记忆"]
    if key == ROUTE:
        resource = {"个人权益": "user_packages", "通用规则": "rag_rules"}.get(slots.get("resource_type"))
        if (not resource or sources != [resource] or gt.get("expected_strategy_applied") != sid
                or required != {old["node_id"]} or revoked or states[0]["status"] != "active"):
            return ["资源来源或有效约定不匹配"]
    elif (len(revoked) != 1 or not has_operation(revoked[0], "INVALIDATE_PROCEDURAL_STRATEGY")
          or old["timestamp"] >= revoked[0]["timestamp"]
          or required != {revoked[0]["node_id"]} or old["node_id"] not in banned
          or gt.get("expected_strategy_applied") or states[0]["status"] != "invalidated"
          or any(slots.get(k) != gt.get(k) for k in ("start_time", "end_time"))):
        return ["缺少停用证据或错误重放已停用约定"]
    return []
