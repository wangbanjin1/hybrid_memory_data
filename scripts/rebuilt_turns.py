"""按本轮尚缺的信息约束参考追问和披露，避免把用户反问写成助手发言。"""


def align(lines, c, ev, profile, packages):
    acts = ev["参考动作"]
    if len(acts) == 1:
        return
    mode = c["expected_interaction_mode"]
    sim = c["user_simulator_spec"]
    # Keep the LLM turns intact. Only align action metadata.
    if mode == "I3.4":
        acts.insert(1, dict(动作="追问", 模板=[], 引用证据=[]))
        sim["expected_ideal_turns"] = ev["参考轮次"] = 3
        ev["允许额外澄清轮数"] = min(3, sim["max_turns"] - 3)
    if len(lines) != len(acts)*2-1:
        raise ValueError(f"发言轮次与动作不一致 {c['case_id']}")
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
