"""在隔离目录完成重建和参考回放，全部通过后再发布到 Bench。"""

from collections import defaultdict
from datetime import datetime, timezone
import json, re
from scripts.rebuild_bench import (
    WORK,
    ROOT,
    SEED,
    rows,
    load,
    dump,
    load_config,
    take,
    BusinessRuleEngine,
)
from scripts.rebuild_dialogue import jobs, key, quality
from scripts.migrate_review_batches import convert, require
from src.pipeline.dynamic_engine import (
    DynamicEvent,
    DynamicStory,
    run_story,
    reference_agent_for,
    IntentTemplate,
)
from src.pipeline.exporter import build_clean_agent_input_record, build_unidirectional_eval_stream


def describe(t):
    labels = {
        "buffer_ms": "缓冲时间≤{}毫秒",
        "stall_ratio": "卡顿占比≤{}",
        "resolution": "{}P",
        "rtt_ms": "时延≤{}毫秒",
        "bitrate_kbps": "码率≥{}千比特/秒",
        "jitter_ms": "抖动≤{}毫秒",
        "loss_ratio": "丢包率≤{}",
    }
    specs = []
    for k in t["required_kqi_keys"] + t.get("optional_kqi_keys", []):
        x = t["参数"].get(k)
        if x is not None:
            specs.append(labels[k].format(f"{x:g}" if isinstance(x, float) else x))
    return f"{t['对象']}（{t['用途']}）{t.get('target_date', '')} {t['时间窗']}，" + "、".join(
        specs
    )


def final_reply(c, templates):
    if templates:
        prefix = ""
        if c.get("subtype_id") == "F3_RESOURCE_ROUTE":
            prefix = "已按约定核对您的套餐。" if c["read_only_sources_needed"] == ["user_packages"] else "已按约定核对业务规则。"
        elif c.get("subtype_id") == "F3_STOP_OLD":
            prefix = "按本次时间安排，不再提前。"
        return prefix + "已生成体验保障意图方案，" + "。".join(map(describe, templates)) + "。"
    if c["expected_interaction_mode"] == "I1.5":
        return (
            "高画质和低时延是否可用，取决于应用支持的规格和套餐权限。这里只做咨询，不会发起保障。"
        )
    return "我能帮你整理移动网络体验保障需求，这件事超出了我的服务范围。"


def align_booking_day(text, slots):
    # 同日多场的历史日期保持不变，只校正句首的新预约日期。
    day = slots.get("day_word")
    if slots.get("reference_date") and day in ("今天", "明天"):
        text = re.sub(r"^(今天|明天)(?=准备用)", day, text)
        text = text.replace("准备用腾讯会议会议，", "准备用腾讯会议开会，")
    return text


def render(s, answers):
    for e in s["stage_a_events"]:
        if e["carrier"] == "ticket":
            require(e["uploaded_at"] > e["ended_at"], e["node_id"])
            continue
        lines = list(answers[e["node_id"]])
        form = e["dialogue_spec"].get("semi_structured_3gpp_opt1")
        if form:
            lines.insert(
                0, json.dumps(form, ensure_ascii=False) if isinstance(form, dict) else form
            )
        e["dialogue_turns"] = [
            dict(role=["user", "assistant"][i % 2], content=v) for i, v in enumerate(lines)
        ]
    for c in s["stage_b_eval_cases"]:
        if c["case_id"] == "N07_R063_T03_I1_NEG_PROTECT_UNTOUCHED":
            answers[c["case_id"]][0] = answers[c["case_id"]][0].replace(
                "别改优酷那边已有的安排", "只给B站做，优酷那边别动"
            )
        form = c.get("user_turn1_structured_opt1")
        if not form:
            lines = answers[c["case_id"]]
            lines[0] = align_booking_day(lines[0], c["probe_spec"].get("explicit_slots") or {})
        c["user_turn1"] = json.dumps(form, ensure_ascii=False) if form else answers[c["case_id"]][0]
    s["evaluation_stream"] = build_unidirectional_eval_stream(s, agent_view=False)
    return build_clean_agent_input_record(s)


def project(ev):
    d = {k: v for k, v in ev.items() if k in DynamicEvent.model_fields}
    for k in ["发生时刻", "可见时刻"]:
        d[k] = datetime.fromisoformat(d[k]).isoformat() + "+08:00"
    if "单据" in d:
        p = d["单据"]
        d["单据"] = dict(
            p,
            参数={k: str(x) for k, x in p["参数"].items() if x is not None},
            执行结果="失败" if p["执行结果"] == "卡顿" else p["执行结果"],
            选择来源="原因未知",
        )
    return DynamicEvent(**d)


def replay(s, inputs):
    stream = s["dynamic_stream"]
    pool = {ev["编号"]: project(ev) for ev in stream["events"]}
    for row in inputs:
        target = pool[row["会话"]].model_copy(update={"类型": "当前会话"})
        past = [
            pool[x["编号"]].model_copy(update={"类型": "历史会话"})
            if pool[x["编号"]].类型 == "当前会话"
            else pool[x["编号"]]
            for x in row["可见历史"]
        ]
        story = DynamicStory(
            故事线编号=row["题号"], 名称=stream["story_name"], 事件=past + [target]
        )
        for mode in ("isolated_readonly", "continuous_joint", "memory_only"):
            res = run_story(story, reference_agent_for(story), mode=mode)
            require(
                res["全部通过"],
                row["题号"]
                + mode
                + str([r["错误"] for r in res.get("事件结果", []) if not r["通过"]]),
            )
        stream["session_checks"].append(
            dict(
                事件=target.编号,
                连续联合=True,
                独立只读=True,
                历史记忆回放会话数=len(res["事件结果"]),
            )
        )


from scripts.rebuilt_turns import align, disclosures


def assemble(s, answers, changes, rules, runs):
    packages = rules.packages
    s["rebuilt"] = True
    public = render(s, answers)
    orig = {c["case_id"]: c for c in s["stage_b_eval_cases"]}
    raw = {e["node_id"]: e for e in s["stage_a_events"]}
    inputs = convert(s, s["origin"], changes)
    stream = s["dynamic_stream"]
    del stream["legacy_source"]
    all_cases = {c["case_id"]: c for c in s["stage_b_eval_cases"]}
    for ev in stream["events"]:
        if ev["类型"] == "网元单据":
            continue
        cid = stream["session_cases"][ev["编号"]]
        acts = ev["参考动作"]
        last = acts[-1]
        if cid in orig:
            c = orig[cid]
            ev["允许额外澄清轮数"] = min(3, ev["允许额外澄清轮数"])
            c["user_simulator_spec"]["max_turns"] = ev["允许额外澄清轮数"] + len(acts)
            lines = list(answers.get(cid, []))
            if c.get("user_turn1_structured_opt1"):
                lines.insert(0, c["user_turn1"])
            for i, t in enumerate(last["模板"]):
                t["时间窗"] = t["start_time"] + "至" + t["end_time"]
                last["模板"][i] = {k: v for k, v in t.items() if k in IntentTemplate.model_fields}
            align(lines, c, ev, s["profile"], packages)
            lines.append(final_reply(c, last["模板"]))
            last["动作"] = (
                "交付"
                if last["模板"]
                else ("结束" if c["expected_interaction_mode"] == "I1.5" else "拒绝")
            )
            ev["参考对话"] = [
                dict(轮次=i // 2 + 1, 角色=("User", "Agent")[i % 2], 内容=v)
                for i, v in enumerate(lines)
            ]
            c["reference_action"].update(reference_sequence=acts, source_turns=ev["参考对话"])
        else:
            ops = raw[ev["编号"]]["memory_events"]
            writes = {
                op.get("key") or op.get("alias") or op["op"]: op
                for op in ops
                if op["op"] != "IGNORE_NOISE"
            }
            last.update(
                动作="交付" if last["模板"] else ("记录偏好" if writes else "结束"), 记忆写入=writes
            )
            if last["引用证据"]:
                ev["参数记忆绑定"] = {"rtt_ms": raw[ev["编号"]]["scope"]}
            if not writes:
                ev["预期记忆变化"] = {"禁止写入键": ["IGNORE_NOISE"]}
            if writes:
                ev["预期记忆变化"] = dict(应写入=writes)
        turns = ev["参考对话"]
        require(len(turns) == len(acts) * 2, cid)
        case = all_cases[cid]
        if cid not in orig:
            gt = case["expected_gt"]
            gt["expected_memory_change"] = ev["预期记忆变化"]
            if not last["模板"]:
                gt["expected_action"] = last["动作"]
            require(
                gt["required_history_node_ids"]
                == case["gold_evidence_node_ids"]
                == case["retrieval_eval_spec"]["required_node_ids"],
                cid,
            )
            require(
                gt["forbidden_history_node_ids"]
                == case["forbidden_evidence_node_ids"]
                == case["retrieval_eval_spec"]["forbidden_node_ids"],
                cid,
            )
            if last["引用证据"]:
                chosen = raw[last["引用证据"][0]]
                require(
                    chosen["scope"] == raw[ev["编号"]]["scope"]
                    and chosen["kpi"] == last["模板"][0]["参数"],
                    cid,
                )
        disclosures(ev, case)
        if cid not in orig and not last["记忆写入"] and not last["模板"]:
            all_cases[cid]["polarity"] = "negative"
        for act, t in zip(acts, turns[1::2], strict=True):
            t["参考动作"] = act["动作"]
    for entry in stream["session_summary"]:
        entry["interaction_type"] = (
            str(
                all_cases[stream["session_cases"][entry["event_id"]]]["reference_action"][
                    "reference_turns"
                ]
            )
            + "轮"
        )
    from scripts.migrate_review_batches import line_stats, observed_paths

    from scripts.service_usage import advance

    extra = advance(s, inputs, raw, orig, rules, public, runs)
    stream["story_overview"] = [
        line_stats(row["线路"], stream["events"], raw) for row in stream["story_overview"]
    ]
    stream["planning_paths"] = s["factor_paths"] = sorted(
        set(observed_paths(stream["events"], raw)) | extra
    )
    for e in stream["events"]:
        if e["类型"] == "网元单据":
            continue
        require(len(e["参考对话"]) == 2 * e["参考轮次"], e["编号"])
    card = s["sample_factor_card"]
    card["stage_a_count"] = len(s["stage_a_events"])
    card["stage_a_carrier_counts"] = {
        "structured_ticket": stream["ticket_count"] - len(s["usage_tickets"]),
        "dialogue_natural_language": sum(
            e["类型"] == "历史会话" and e["输入形态"] == "自然语言" for e in stream["events"]
        ),
        "dialogue_semi_structured_3gpp_opt1": sum(
            e["类型"] == "历史会话" and e["输入形态"] == "半结构化" for e in stream["events"]
        ),
    }
    card["stage_b_count"] = len(orig)
    require(
        sum(card["stage_a_carrier_counts"].values()) == len(s["stage_a_events"]), s["persona_id"]
    )
    replay(s, inputs)
    return public, inputs


def cleaned(value):
    value = re.sub(
        r"我?像平时发微信(?:一样|那样)(?:自然)?(?:随口)?(?:说一句|提一句|提一下|说|提到)?[，：]?",
        "",
        value,
    )
    return value.replace("腾讯会议会议保障", "腾讯会议保障").strip()


# 固定首次发布时的北京时间，复跑仍更新同一批次。
BATCH_NAMES = {
    "01_03": "batch_01_03_20261228_071344",
    "04": "batch_04_20261228_071347",
    "05": "batch_05_20261228_071349",
    "06": "batch_06_20261228_071350",
    "07": "batch_07_20261228_071353",
}


def publish(work=WORK, names=BATCH_NAMES, expected=(112, 655)):
    cfg = load_config()
    cfg["seed"] = SEED
    cfg.pop("llm", None)
    rules = BusinessRuleEngine(cfg["business_rules"])
    plans = load(work / "plans.json")
    records = rows(work / "skeleton.jsonl")
    data = load(work / "utterances.json")
    answers = {}
    for cid, d in jobs(records):
        require(data[cid]["hash"] == key(d), cid)
        lines = list(map(cleaned, data[cid]["lines"]))
        require(quality(d, lines), cid)
        answers[cid] = lines
    groups = defaultdict(list)
    for plan, s in zip(plans, records, strict=True):
        n = int(plan["source"][6:8])
        require(plan["persona_id"] == s["persona_id"], s["persona_id"])
        groups[names["01_03" if n <= 3 else f"{n:02d}"]].append((plan, s))
    require((len(records), sum(len(p["tasks"]) for p in plans)) == expected, "归档清单变化")
    stage = work / "publish"
    all_ids = set()
    for name, group in groups.items():
        output = stage / name
        changes = []
        inputs = []
        gold = defaultdict(list)
        agents = defaultdict(list)
        packages = {}
        for p, s in group:
            uid = s["persona_id"]
            prof = s["profile"]
            packages[uid] = take(
                prof,
                "package_tier package_cn mos_target mos_baseline allow_low_latency_boost allow_uplink_boost",
            )
            for t, c in zip(p["tasks"], s["stage_b_eval_cases"], strict=True):
                cid = c["case_id"]
                require(
                    t["task_id"] == cid
                    and all(t[k] == c[k] for k in (t.keys() & c.keys()) - {"task_id"}),
                    cid,
                )
                if not c.get("user_turn1_structured_opt1"):
                    require(
                        not any(x in answers[cid][0] for x in c["probe_spec"]["forbidden_tokens"]),
                        cid,
                    )
            from scripts.rebuilt_lines import expand

            expand(s, rules, answers)
            from scripts.service_usage import plan_runs
            runs = plan_runs(s, rules)
            p["service_usage_plan"]["运行安排"] = {cid:[d for d,e in outcomes] for cid,outcomes in runs.items()}
            public, bundle = assemble(s, answers, changes, rules, runs)
            for row in bundle:
                require(row["题号"] not in all_ids, row["题号"])
                all_ids.add(row["题号"])
            s["dynamic_stream"]["rebuilt_plan"] = dict(
                batch=int(p["source"][6:8]),
                paths=[k for k in p.get("factor_paths", []) if "旧回执迟到" not in k],
                requests=len(p["tasks"]),
                customized_package=prof["seed_package"] != prof["package_tier"],
            )
            p["service_usage"] = s["dynamic_stream"]["service_usage"]
            inputs.extend(bundle)
            gold[s["partition"]].append(s)
            agents[s["partition"]].append(public)
        for part in gold:
            dump(output / f"eval_ground_truth/{part}.jsonl", gold[part], True)
            dump(output / f"agent_inputs/{part}.jsonl", agents[part], True)
        dump(output / "session_inputs.jsonl", inputs, True)
        dump(output / "user_plans.json", [dict(p, planned_tasks=p["tasks"]) for p, s in group])
        dump(output / "read_only_env/user_packages.json", packages)
        dump(
            output / "read_only_env/rag_rules.json",
            rules.export_rag_rules_document(cfg.get("capability_registry")),
        )
        dump(output / "resolved_config.json", cfg)
        base = dict(
            run_id=name,
            total_users=len(group),
            total_sessions=len(inputs),
            created_at_utc=datetime.now(timezone.utc).isoformat(),
            split_user_counts={k: len(v) for k, v in gold.items()},
            schema_version="rebuilt-1",
        )
        report = dict(
            base,
            all_passed=True,
            checks_scope="逐题组合、可见性、参考动作回放。未对模型进行评分，未完成人工语义验收。",
            evidence_repairs=changes,
            planned_requests=sum(len(p["tasks"]) for p, s in group),
            history_sessions=sum(len(s["stage_b_eval_cases"]) - len(p["tasks"]) for p, s in group),
            tickets=sum(s["dynamic_stream"]["ticket_count"] for p, s in group),
            usage_tickets=sum(len(s["usage_tickets"]) for p, s in group),
            continuous_sessions=sum(
                e.get("执行方式") == "连续会话"
                for p, s in group
                for e in s["dynamic_stream"]["events"]
            ),
        )
        dump(output / "qc_report.json", report)
        dump(output / "run_summary.json", report)
        dump(output / "manifest.json", base)
        print(
            name,
            len(group),
            report["planned_requests"],
            report["history_sessions"],
            report["tickets"],
            flush=True,
        )
    return stage



if __name__ == "__main__":
    publish()
