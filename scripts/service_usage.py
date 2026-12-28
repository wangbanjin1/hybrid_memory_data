"""以会话结束后的实际使用为单位生成单据，历史快照对照题独立回放。"""

from datetime import datetime, timedelta
from pathlib import Path
import random, json
from src.pipeline.storyline_engine import _build_ticket_node
from scripts.migrate_review_batches import history, public, require

CONFIG = json.loads(
    (Path(__file__).resolve().parents[1] / "configs/service_usage.json").read_text("utf8")
)
STAGE = "故事线 / 初始状态 / 服务使用阶段 / "
FREQ = "故事线 / 初始状态 / 服务使用频率 / "
USE = "故事线 / 历史事件与证据 / 方案采纳与运行 / "


def initial_usage(uid, prior):
    rng = random.Random("stage:" + uid)
    stage = CONFIG["阶段指定"].get(uid) or (
        rng.choice(["初期使用", "稳定使用", "长期使用"]) if prior else "首次使用"
    )
    require(not (prior and stage == "首次使用"), uid)
    levels = ("低频", "中频", "高频")
    weights = CONFIG["使用权重"][stage]
    require(set(weights) == set(levels) == set(CONFIG["使用概率"]), stage)
    freq = rng.choices(levels, [weights[level] for level in levels])[0]
    return dict(阶段=stage, 频率=freq, 依据="模拟设定")


def band(count, days):
    low, high = CONFIG["每周使用分界"]
    rate = count * 7 / days
    return "低频" if rate <= low else "中频" if rate <= high else "高频"


def schedule_history(usage, events, uid):
    """先核算必需证据和空闲日，再从可行档位选取预算。"""
    count = sum(x["carrier"] == "ticket" for x in events)
    used = {datetime.fromisoformat(x["timestamp"]).date() for x in events}
    days = (max(used) - min(used)).days + 1 if used else 0
    usage.update(历史天数=days, 证据单据数=count, 计划历史单据=count, 补充使用日期=[])
    if not used:
        return
    free = [min(used) + timedelta(days=i) for i in range(days)]
    free = [day for day in free if day not in used]
    rng = random.Random("budget:" + uid)
    # 每周至多补一笔。任务需要的证据不因取值不符而删除。
    choices = {}
    for n in range(0, min(len(free), (days+6)//7)+1):
        choices.setdefault(band(count+n, days), []).append(n)
    usage["候选频率"] = list(choices)
    weights = CONFIG["使用权重"][usage["阶段"]]
    if usage["频率"] not in choices:
        usage["原抽取频率"] = usage["频率"]
        usage["频率"] = rng.choices(list(choices), [weights[x] for x in choices])[0]
    options = choices[usage["频率"]]
    n = rng.choice([i for i in options if i] or [0])
    usage.update(计划历史单据=count+n, 补充使用日期=sorted(d.isoformat() for d in rng.sample(free,n)))


def plan_usage(s):
    prior = s["stage_a_events"]
    plan = s.get("sample_factor_card", {}).get("service_usage_plan")
    usage = dict(plan or initial_usage(s["persona_id"], bool(prior)))
    if plan:
        count = sum(e["carrier"] == "ticket" for e in prior)
        require(count == plan["计划历史单据"], s["persona_id"])
        if prior:
            require(band(count, plan["历史天数"]) == plan["频率"], s["persona_id"])
    usage["初始记录数"] = len(prior)
    return usage


def intent_runs(c, profile, usage, rules):
    cid = c["case_id"]
    gt = c.get("gold_intent_template") or {}
    intents = gt.get("multi_intents") or ([gt] if gt else [])
    forced = CONFIG["运行指定"].get(cid)
    if forced is not None:
        require(len(forced) == len(intents), cid)
    for i, t in enumerate(intents, 1):
        rng = random.Random(f"{cid}:run:{i}")
        state = (
            forced[i - 1]
            if forced
            else (
                "按方案运行"
                if rng.random() < CONFIG["使用概率"][usage["频率"]]
                else rng.choice(["未采纳", "采纳后未使用"])
            )
        )
        key = f"{profile['persona_id']}_U{c['session_event_id'].removeprefix('请求')}_{i}"
        decision = dict(
            序号=i,
            应用=t.get("app_cn") or rules.apps[t["app"]]["cn"],
            用途=t["sub_service"],
            状态=state,
        )
        if state in ("未采纳", "采纳后未使用"):
            yield decision, None
            continue
        require(state in ("按方案运行", "调整后运行"), cid)
        start = datetime.fromisoformat(t["target_date"] + " " + t["start_time"])
        require(
            start >= datetime.fromisoformat(c["query_timestamp"]) and t["duration_min"] > 0, cid
        )
        kqi = dict(t["kqi"])
        if state == "调整后运行":
            kqi.update(t["actual_kqi"])
            require(kqi != t["kqi"], cid)
        if not forced and state == "按方案运行" and kqi.get("rtt_ms") and rng.random() < CONFIG["调整概率"]:
            biz = rules.resolve_business_id(t["app"], t["sub_service"])
            for value in sorted(rules.clean_rtt_options(biz, profile["package_tier"])):
                if value >= kqi["rtt_ms"]:
                    continue
                alt = dict(kqi, rtt_ms=value)
                checked = rules.ensure_meets_baseline(profile["package_tier"], biz, alt, t["sub_service"])
                if checked == alt:
                    kqi = alt
                    decision.update(状态="调整后运行", 原时延=t["kqi"]["rtt_ms"], 实际时延=value)
                    break
        cell = rng.choice(profile["cell_ids"])
        e = _build_ticket_node(
            profile["persona_id"],
            i,
            start,
            t["duration_min"],
            t["app"],
            t["sub_service"],
            cell,
            "cell:" + cell,
            kqi,
            rules,
            profile["package_tier"],
            rng=rng,
        )
        if any(
            e["kpi"].get(k) != kqi.get(k)
            for k in t.get("required_kqi_keys", []) + t.get("optional_kqi_keys", [])
        ):
            decision["状态"] = "调整后运行"
        e.update(
            node_id=key,
            source_case=cid,
            intent_index=i,
            source_event=c["session_event_id"],
            input_modality="structured_ticket",
            module_id="SESSION_USAGE",
            memory_events=[],
            coop_mode="使用_" + decision["状态"],
        )
        tp = e["ticket_payload"]
        tp["record_id"] = "EXP_" + key
        # 单据由环境生成，不把模拟决策和参考答案写入被测端。
        lo, hi = CONFIG["正常上报分钟"]
        require(
            lo
            <= (
                datetime.fromisoformat(tp["uploaded_at"]) - datetime.fromisoformat(tp["end_time"])
            ).total_seconds()
            / 60
            <= hi,
            cid,
        )
        decision.update(单据=key, 上报=tp["uploaded_at"])
        yield decision, e


def plan_runs(s, rules):
    """在渲染会话前确定每项交付的后续使用，交付和实际运行分别记录。"""
    plan = plan_usage(s)
    requests = [dict(c,session_event_id=f"请求{i}") for i,c in enumerate(s["stage_b_eval_cases"],1)
                if not c.get("e4_stage_pair")]
    for event in s["stage_a_events"]:
        if event["carrier"] == "ticket":
            continue
        eid = event["node_id"]
        targets = [dict(t,sub_service=t["用途"]) for t in event.get("branch",{}).get("templates",[])]
        requests.append(dict(case_id=s["persona_id"]+"_TH_"+eid.split("_")[-1],
            session_event_id=eid,query_timestamp=event["timestamp"],
            gold_intent_template={"multi_intents":targets} if targets else {}))
    return {r["case_id"]:list(intent_runs(r,s["profile"],plan,rules)) for r in requests}


def advance(s, inputs, raw, orig, rules, agent, runs):
    stream = s["dynamic_stream"]
    events = stream["events"]
    by_id = {e["编号"]: e for e in events}
    requests = {r["题号"]: r for r in inputs}
    usage = plan_usage(s)
    stream["service_usage"] = usage
    s["sample_factor_card"]["service_usage"] = usage
    paths = {STAGE + usage["阶段"], FREQ + usage["频率"]}
    receipts = []
    timeline = [public(e) for e in s["stage_a_events"]]
    cases = {c["case_id"]: c for c in s["stage_b_eval_cases"]}
    for ev in sorted(events, key=lambda x: x["发生时刻"]):
        if ev["类型"] == "网元单据":
            continue
        cid = stream["session_cases"][ev["编号"]]
        c = cases[cid]
        row = requests[cid]
        if c.get("e4_stage_pair") or "分阶段历史" in row:
            ev["执行方式"] = "阶段快照"
            continue
        ev["执行方式"] = "连续会话" if cid in orig else "历史回放"
        available = [x for x in timeline if x["可见时刻"] < row["时间"]]
        row["可见历史"] = sorted(available, key=lambda x: x["可见时刻"])
        require(set(c["gold_evidence_node_ids"]) <= {x["编号"] for x in available}, cid)
        c["visible_history_ids"] = [x["编号"] for x in row["可见历史"]]
        ev["此前记录数"] = len(c["visible_history_ids"])
        ev["运行情况"] = []
        turns = [
            dict(role="user" if t["角色"] == "User" else "assistant", content=t["内容"])
            for t in ev["参考对话"]
        ]
        if cid in orig:
            timeline.append(dict(编号=ev["编号"], 类型="历史会话", 可见时刻=row["时间"], 内容=turns))
        require(len(runs[cid]) == len(ev["参考动作"][-1]["模板"]),cid)
        for decision, e in runs[cid]:
            ev["运行情况"].append(decision)
            paths.add(USE + decision["状态"])
            if not e:
                continue
            receipts.append(e)
            raw[e["node_id"]] = e
            ticket = history(e, ev["子线"])
            ticket["来源会话"] = ev["编号"]
            ticket["单据"]["选择来源"] = "用户自主选择"
            ticket["内容"]["purpose"] = (
                f"第{decision['序号']}项业务{decision['状态']}，结束后上传。"
            )
            events.append(ticket)
            timeline.append(public(e))
    events.sort(key=lambda e: e["发生时刻"])
    s["usage_tickets"] = receipts
    # 连续执行按上报时间挂载。之前会话内容由执行器自行保留，不传参考动作。
    queries = {c["case_id"]: c for c in agent["stage_b_queries"]}
    continuous = [dict(时间=e["ingested_at"], 类型="网元单据", 内容=e["ticket_payload"])
                  for e in agent["stage_a_events"] if e["carrier"] == "ticket"]
    for cid in runs:
        row = requests[cid]
        prompt = queries.get(cid) or dict(case_id=cid, query_timestamp=row["时间"],
                 input_modality=cases[cid]["input_modality"], user_turn1=row["首轮输入"])
        continuous.append(dict(时间=row["时间"], 类型="会话", 内容=prompt))
    continuous.extend(
        dict(时间=e["uploaded_at"], 类型="网元单据", 内容=e["ticket_payload"]) for e in receipts
    )
    agent["continuous_stream"] = sorted(continuous, key=lambda x: x["时间"])
    usage["会话后单据"] = len(receipts)
    stream["history_count"] += len(receipts)
    stream["ticket_count"] += len(receipts)
    stream["ticket_ratio"] = (
        stream["ticket_count"] / stream["history_count"] if stream["history_count"] else None
    )
    return paths
