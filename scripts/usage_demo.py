"""多线演示中，引用历史的会话和新运行分开记账。"""
from datetime import datetime, timedelta
from scripts.service_usage import CONFIG, STAGE, FREQ, USE, band
from scripts.generate_dynamic_batch5 import _ticket_event
from scripts.migrate_review_batches import require


def receipt(uid, e, index, profile):
    t, = e.参考动作[-1].模板
    start = datetime.fromisoformat(t.target_date + "T" + t.start_time + ":00+08:00")
    require(start >= datetime.fromisoformat(e.发生时刻), uid)
    cell = profile["cell_ids"][0]
    delay = 1 + sum(map(ord, uid + e.编号)) % 20
    return _ticket_event(f"E{index}", e.子线, start.isoformat(),
        (start + timedelta(minutes=t.duration_min+delay)).isoformat(),
        tkt_id=f"TKT_{uid}_{index}", app_id=t.app, svc=t.用途,
        duration_min=t.duration_min, cell_id=cell,
        venue=profile["location_mapping_hidden"].get(cell, "常用场所"),
        params={k:int(v) if isinstance(v,float) and v.is_integer() else v for k,v in t.参数.items()}, mos=max(4.5,profile.get("mos_baseline") or 0),
        purpose="本次会话后实际使用，结束后上报。")


def extend_demo(story, profile):
    uid = story.故事线编号
    stage, freq, target, actions = CONFIG["多线演示"][uid]
    index = max(int(e.编号[1:]) for e in story.事件 if e.编号.startswith("E"))
    refs = {}
    for ev in list(story.事件):
        if ev.单据 or not ev.参考动作[-1].模板:
            continue
        choice = actions[ev.编号]
        if choice == "按方案运行":
            index += 1
            ticket = receipt(uid, ev, index, profile)
            refs[ev.编号] = ticket.model_dump()
            if ev.类型 == "历史会话":
                story.事件.append(ticket)
        elif choice.startswith("E"):
            ticket = next(x for x in story.事件 if x.编号 == choice)
            refs[ev.编号] = ticket.model_dump()
    story.事件.sort(key=lambda x:x.发生时刻)
    return refs


def attach_demo(s, agent, plan, refs):
    from scripts.publish_dynamic_batch5_to_studio import _public_ticket, _to_stage_a_event
    uid = s["persona_id"]
    stage, freq, target, actions = CONFIG["多线演示"][uid]
    stream = s["dynamic_stream"]
    events = stream["events"]
    by_id = {x["编号"]:x for x in events}
    days = (datetime.fromisoformat(events[-1]["发生时刻"]).date() -
            datetime.fromisoformat(events[0]["发生时刻"]).date()).days
    require(stream["ticket_count"] == target and (not days or band(target, days)==freq), (uid,days,target))
    usage = dict(阶段=stage,频率=freq,历史天数=days,计划历史单据=target,
                 初始记录数=len(s["stage_a_events"]),依据="演示指定",会话后单据=len(refs))
    links = []
    paths = {STAGE + stage, FREQ + freq}
    for ev in list(events):
        if ev["单据"]:
            continue
        eid = ev["编号"]
        ev.update(执行方式="连续会话",运行情况=[],此前记录数=sum(x["可见时刻"]<ev["发生时刻"] for x in events))
        if not ev["参考动作"][-1]["模板"]:
            continue
        t, = ev["参考动作"][-1]["模板"]
        state = "按方案运行" if eid in refs else actions[eid]
        result = dict(序号=1,应用=t["对象"],用途=t["用途"],状态=state)
        paths.add(USE+state)
        ev["运行情况"].append(result)
        if eid not in refs:
            continue
        ticket = refs[eid]
        key = ticket["编号"]
        if key not in by_id:
            events.append(ticket)
            stream["ticket_count"] += 1
            stream["history_count"] += 1
            for row in stream["story_overview"]:
                if row["线路"]==ev["子线"]:
                    row["单据"] += 1
        else:
            ticket = by_id[key]
        ticket["来源会话"]=eid
        result.update(单据=key,上报=ticket["可见时刻"])
        raw = _to_stage_a_event(uid,ticket,events.index(ticket)+1)
        raw.update(source_event=eid,intent_index=1)
        links.append(raw)
    stream["ticket_ratio"]=stream["ticket_count"]/stream["history_count"]
    stream["service_usage"]=plan["service_usage"]=usage
    plan["service_usage_plan"]=dict(usage,运行安排=actions)
    s["factor_paths"]=stream["planning_paths"]=sorted(set(s["factor_paths"]) | paths)
    s["usage_tickets"]=links
    queries={c["session_event_id"]:q for c,q in zip(s["stage_b_eval_cases"],agent["stage_b_eval_cases"],strict=True)}
    agent["continuous_stream"]=sorted([dict(时间=e["可见时刻"],类型="网元单据" if e["单据"] else "会话",
        内容=_public_ticket(e["内容"]) if e["单据"] else queries[e["编号"]]) for e in events],key=lambda x:x["时间"])

