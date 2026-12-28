"""按本轮尚缺的信息约束参考追问和披露，避免把用户反问写成助手发言。"""

from scripts.migrate_review_batches import cn


def align(lines, c, ev, profile, packages):
    acts = ev["参考动作"]
    if len(acts) == 1:
        return
    mode = c["expected_interaction_mode"]
    sim = c["user_simulator_spec"]
    slots = sim["hidden_slots"]
    gt = c["gold_intent_template"] or {}
    names = {
        "rtt_ms": "时延上限",
        "resolution": "画质",
        "jitter_ms": "抖动上限",
        "bitrate_kbps": "最低速率",
        "buffer_ms": "缓冲时间上限",
        "loss_ratio": "丢包率上限",
    }
    fields = "、".join(names[k] for k in gt.get("required_kqi_keys", []))
    intro = []
    if "venue" in slots:
        intro.append("使用地点")
    if "confirmed_app" in slots:
        intro.append("应用名称")
    if "confirmed_sub_service" in slots:
        intro.append("具体用途")
    if mode == "I3.4":
        cap = packages[profile["package_tier"]]["max_resolution_by_business"].get(gt["business_id"])
        limit = f"您的套餐对这项业务最高支持{cap}P。" if cap else "这项业务没有单独列出画质上限。"
        lines[1:2] = [
            f"请问您希望{fields}分别是多少？",
            "我想先问一下，我的套餐最高支持什么画质？时延也有固定上限吗？",
            limit + "时延还要结合业务规格确认。您这次希望按什么要求来？",
        ]
        acts.insert(1, dict(动作="追问", 模板=[], 引用证据=[]))
        sim["expected_ideal_turns"] = ev["参考轮次"] = 3
        ev["允许额外澄清轮数"] = min(3, sim["max_turns"] - 3)
    elif "selected_session_time" in slots:
        lines[1] = "当天有多条记录，您指的是哪个时段的那次？"
    elif mode == "I2.7":
        other = "、".join(map(cn, gt.get("protected_untouched_apps", []))) or "其他应用"
        lines[1:3] = [f"确认一下，{other}的设置保持原样，对吗？", "对，只改我刚才说的那一项。"]
    elif mode == "I2.4":
        lines[1:3] = ["这次按您刚说的时间和参数来，不沿用其他设置，对吗？", "对，以这次说的为准。"]
    elif not slots and gt:
        lines[1:3] = ["按刚才的要求整理保障方案，还有其他限制吗？", "没有，按刚才说的来。"]
    elif slots.get("user_facing_kqi"):
        ask = "、".join(intro) or fields
        lines[1] = f"还需要确认一下{ask}，方便补充吗？"
        if mode == "I2.9":
            lines[1] = f"是希望为这个时段生成保障方案吗？您对{fields}有什么要求？"
    sim["max_turns"] = ev["参考轮次"] + ev["允许额外澄清轮数"]


def disclosures(ev, case):
    acts = ev["参考动作"]
    rules = []
    for i, a in enumerate(acts[:-1]):
        field = "套餐咨询" if len(acts) == 3 and i == 0 else "补充要求"
        a.update(动作="追问", 字段=[field])
        rules.append(dict(字段=field, 回复值=ev["参考对话"][2 * i + 2]["内容"], 触发动作="补充"))
    ev["可按需披露"] = rules
    case["follow_up_turns"] = [
        dict(trigger_field=d["字段"], action_type="补充", user_reply=d["回复值"], updated_params={})
        for d in rules
    ]
    case["user_simulator_spec"].update(disclosure_rules=rules, reference_turns=len(acts))
    if case.get("probe_spec"):
        case["user_simulator_spec"]["reply_rule"] = (
            "；".join(f"被问及{r['字段']}时回答“{r['回复值']}”" for r in rules)
            if rules else "首轮已提供本次请求，无需追加信息。"
        )
    case["reference_action"].update(
        final_action=acts[-1]["动作"], reference_turns=len(acts), reference_sequence=acts
    )
