"""将冻结旧批次转换为独立的逐会话评审批次，不向原目录回写，不调用模型。"""

from __future__ import annotations

import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.publish_dynamic_batch5_to_studio import _to_stage_b_case
from src.assessment_plan import profile_trial as pt
from src.pipeline.qa_workbench_builder import classify_reference_action

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs" / "archived"
SPLITS = ("Dev", "Eval", "Held-out")
ACTIONS = {
    "alias_dialogue": "确认应用别名和常用设置",
    "clarify_learn": "澄清需求并记录处理习惯",
    "branch_start": "识别临时偏好和有效期",
    "hypothetical_consult": "只回答咨询，不记录为偏好",
    "dual_source_conflict_dialogue": "区分历史记录与本次明确要求",
    "chitchat_clue_dialogue": "从闲聊中识别有效线索",
    "overrule_procedural_dialogue": "停止沿用已撤销的处理习惯",
}
OPS = dict(
    RECORD_OCCURRENCE="记录使用次数",
    IGNORE_NOISE="排除干扰",
    SET_ACTIVE_PREF="设置偏好",
    UPSERT_CANDIDATE="保留候选偏好",
    BIND_CELL_VENUE="记录常用地点",
    UPSERT_EXPRESSION="记录应用别名",
    MERGE_CELL_PREF_TO_VENUE="合并同一地点的偏好",
    RECORD_PASSIVE_DEGRADATION_ONLY="只记录网络异常",
    EXPIRE_TTL_PREF="临时偏好到期",
    ADD_PROCEDURAL_STRATEGY="记录处理习惯",
    RESOLVE_DUAL_SOURCE_CONFLICT="解决记录冲突",
    IMPLICIT_MIGRATION_SUPERSEDE="更新长期偏好",
    INVALIDATE_PROCEDURAL_STRATEGY="撤销处理习惯",
)
ANCHORS = dict(
    Stage1_Freeze="早期记录",
    StageA_End="历史结束",
    During_TTL="临时偏好生效期间",
    After_TTL="临时偏好到期后",
    Migration_Promoted="新习惯形成后",
    Migration_Mid="习惯改变期间",
    Stage1_Freeze_vs_StageA_End="对比早期和最终记录",
)


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def rows(path):
    return (
        [
            json.loads(line)
            for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
        if path.exists()
        else []
    )


def dump(path, data, lines=False):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data)
        if lines
        else json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf8",
    )


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def cn(key):
    return pt.APPS.get(key, {}).get("cn") or key or "未指定应用"


def rename(obj, uid, prefix):
    # 按批次隔离重号，只改标识符，不改用户表达或话术。
    if not prefix:
        return obj
    if isinstance(obj, list):
        return [rename(x, uid, prefix) for x in obj]
    if isinstance(obj, dict):
        return {rename(k, uid, prefix): rename(v, uid, prefix) for k, v in obj.items()}
    if isinstance(obj, str) and re.fullmatch(re.escape(uid) + r"(?:_[A-Za-z0-9_]+)?", obj):
        return prefix + obj
    return obj


def form(raw):
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def stamp(e):
    return e.get("uploaded_at") or e["timestamp"]


def overview_profile(s, lines, assignments=None):
    p = s["profile"]
    apps = p.get("original_apps") or p.get("dominant_apps") or []
    hours = p.get("active_hours") or []
    trace = []
    groups = {}
    for e in s["stage_a_events"]:
        key = e["app"], e["sub_service"]
        name = assignments[e["node_id"]] if assignments else lines[key]
        if assignments and e["scope"] == "noise":
            continue
        groups.setdefault((*key, name), []).append(e)
    for (app, service, name), hist in groups.items():
        used = sorted({int(e["timestamp"][11:13]) for e in hist})
        trace.append(
            dict(
                子线=name,
                应用=f"{cn(app)} · {service}",
                路径=[],
                六维对照=[
                    dict(
                        维度="业务偏好",
                        需求=cn(app),
                        观测="、".join(map(cn, apps)) or "未记录",
                        判断="属于常用应用" if app in apps else "未列为常用应用",
                    ),
                    dict(
                        维度="上网规律",
                        需求="、".join(f"{h}:00" for h in used),
                        观测="、".join(f"{h}:00" for h in hours) or "未记录",
                        判断="时段相符" if set(used) <= set(hours) else "有常用时段外的记录",
                    ),
                ],
            )
        )
    return dict(
        画像种子=s["source_seed_id"],
        职业画像=p.get("archetype"),
        活跃周期=p.get("activity_tier"),
        套餐档位=p.get("package_cn"),
        体验分基线=p.get("mos_baseline"),
        支持低时延加速=p.get("allow_low_latency_boost"),
        支持上行加速=p.get("allow_uplink_boost"),
        常用应用=list(map(cn, p.get("dominant_apps") or apps)),
        活跃时段=hours,
        历史网络特征=p.get("metrics_summary"),
        主沟通性格=p.get("communication_personality"),
        说话风格=p.get("speaking_style"),
        常用口头禅=p.get("verbal_habits"),
        场所映射=p.get("location_mapping_hidden"),
        个性化表达映射=p.get("private_aliases"),
        画像溯源=dict(子线证据=trace, 原始应用=list(map(cn, apps))) if trace else None,
    )


def template(t):
    kqi = t.get("kqi") or {}
    required = t.get("required_kqi_keys") or [
        k for k in ("resolution", "rtt_ms", "jitter_ms") if kqi.get(k) is not None
    ]
    return dict(
        t, 对象=cn(t.get("app")), 用途=t.get("sub_service"), 参数=kqi, required_kqi_keys=required
    )


def history(e, line):
    ticket = e["carrier"] == "ticket"
    semi = e["input_modality"].startswith("semi")
    at = e["timestamp"]
    ops = [OPS[op["op"]] for op in e["memory_events"]]
    base = dict(
        编号=e["node_id"],
        子线=line,
        发生时刻=at,
        可见时刻=stamp(e),
        类型="网元单据" if ticket else "历史会话",
        输入形态="网元单据" if ticket else "半结构化" if semi else "自然语言",
        应用=cn(e["app"]),
        记忆处理=ops,
    )
    if ticket:
        p = e["ticket_payload"]
        status = "卡顿" if e["run_status"] == "stalling" else "成功"
        purpose = e["coop_mode"].split("_", 1)[-1].replace("TTL", "临时设置")
        return dict(
            base,
            内容=dict(
                p,
                app_cn=cn(e["app"]),
                ticket_id=p["record_id"],
                params=e["kpi"],
                purpose=purpose,
                execution_result=status,
            ),
            单据=dict(
                单据编号=p["record_id"],
                对象=cn(e["app"]),
                用途=e["sub_service"],
                参数=e["kpi"],
                选择来源="原单据未标注",
                执行结果=status,
            ),
        )
    turns = e["dialogue_turns"]
    require(
        [t["role"] for t in turns] == ["user", "assistant"] * (len(turns) // 2) and turns,
        e["node_id"],
    )
    meaning = e["branch"]["title"] if "branch" in e else ACTIONS[e["role"]]
    actions = []
    dialogue = []
    for i, t in enumerate(turns):
        row = dict(轮次=i // 2 + 1, 角色="Agent" if i % 2 else "User", 内容=t["content"])
        if i % 2:
            action = meaning if i == len(turns) - 1 else "追问确认"
            row.update(参考动作=action)
            actions.append(dict(动作=action, 引用证据=[], 模板=[]))
        dialogue.append(row)
    first = turns[0]["content"]
    return dict(
        base,
        内容=form(first) if semi else first,
        参考对话=dialogue,
        参考动作=actions,
        参考轮次=len(actions),
        题目设计用意=meaning,
        评测能力=[meaning],
        记忆解决说明="、".join(ops) or "原记录未标注记忆变化",
        动态模拟提示词="仅在对方追问后补充原对话下一轮中的信息。不得自行增加原对话中没有的要求。"
        if len(actions) > 1
        else "",
    )


def current(c, line, num):
    spec = c["user_simulator_spec"]
    _, badge, _ = classify_reference_action(c)
    title = c.get("task_title") or c.get("eval_focus") or "理解当前请求"
    focus = re.sub(r"^[A-Z]\d+(?:\.\d+)?[ _·]*", "", title)
    semi = c["input_modality"].startswith("semi")
    gt = c.get("gold_intent_template") or {}
    templates = [template(t) for t in gt.get("multi_intents") or ([gt] if gt else [])]
    count = spec["expected_ideal_turns"]
    final = (
        "生成意图模板"
        if gt
        else ("回答咨询" if c["expected_interaction_mode"] == "I1.5" else "不生成意图模板")
    )
    # 原题只有首轮和交互规则。展示原有动作目标，不编造后续发言。
    acts = [dict(动作="追问或确认", 引用证据=[], 模板=[]) for _ in range(count - 1)]
    acts.append(dict(动作=final, 引用证据=c["gold_evidence_node_ids"], 模板=templates))
    return dict(
        编号=f"请求{num}",
        类型="当前会话",
        子线=line,
        发生时刻=c["query_timestamp"],
        可见时刻=c["query_timestamp"],
        输入形态="半结构化" if semi else "自然语言",
        内容=c["user_turn1_structured_opt1"] if semi else c["user_turn1"],
        参考动作=acts,
        参考轮次=count,
        允许额外澄清轮数=max(0, spec["max_turns"] - count),
        参考对话=[],
        禁用证据=c["forbidden_evidence_node_ids"],
        评测能力=[focus],
        题目设计用意=c.get("eval_focus") or focus,
        记忆解决说明="、".join(
            (c.get("retrieval_eval_spec") or {}).get("target_memory_items") or []
        ),
        动态模拟提示词=" ".join(
            str(v) for v in (spec.get("persona_behavior"), spec.get("reply_rule")) if v
        ),
        补充信息=spec.get("hidden_slots") or {},
        原题动作=badge,
        历史阶段=ANCHORS[c["checkpoint_anchor"]],
    )


def current_inputs(s, c, changes):
    hist = s["stage_a_events"]
    anchors = {t["checkpoint_label"]: t for t in s["multi_point_snapshots"]}

    def visible(key):
        if not hist:
            return []
        a = anchors[key]
        require(hist[a["node_index"]]["node_id"] == a["node_id"], c["case_id"])
        return [e for e in hist[: a["node_index"] + 1] if stamp(e) <= c["query_timestamp"]]

    keys = c.get("e4_stage_pair") or [c["checkpoint_anchor"]]
    contexts = {k: visible(k) for k in keys}
    available = {e["node_id"] for e in contexts[keys[-1]]}
    refs = c["gold_evidence_node_ids"]
    bad = [x for x in refs if x not in available]
    if bad:
        require(
            (
                keys == ["After_TTL"]
                or (s.get("rebuilt") and keys == ["Stage1_Freeze"] and c["primary_tag"] == "F2")
            )
            and set(bad) <= {e["node_id"] for e in hist},
            c["case_id"],
        )
        kept = [x for x in refs if x in available]
        require(kept, c["case_id"])
        changes.append(dict(原题=c["case_id"], 剔除不可见记录=bad, 保留依据=kept))
        c["gold_evidence_node_ids"] = kept
        for section in ["retrieval_eval_spec", "expected_gt", "probe_spec"]:
            block = c.get(section) or {}
            for k in ["gold_evidence_node_ids", "required_history_node_ids", "required_node_ids"]:
                if k in block:
                    block[k] = kept
    return contexts


def public(e):
    if e["carrier"] == "ticket":
        return dict(编号=e["node_id"], 可见时刻=stamp(e), 类型="网元单据", 内容=e["ticket_payload"])
    return dict(
        编号=e["node_id"],
        可见时刻=stamp(e),
        类型="历史会话",
        内容=[{k: t[k] for k in ("role", "content")} for t in e["dialogue_turns"]],
    )


def session(uid, event, cid, contexts):
    row = dict(
        故事线=uid,
        会话=event["编号"],
        题号=cid,
        时间=event["发生时刻"],
        输入形态=event["输入形态"],
        首轮输入=event["内容"],
    )
    for hist in contexts.values():
        require(all(stamp(e) <= row["时间"] and e["node_id"] != event["编号"] for e in hist), cid)
    row["可见历史"] = [public(e) for e in list(contexts.values())[-1]]
    if len(contexts) > 1:
        row["分阶段历史"] = {k: [public(e) for e in hist] for k, hist in contexts.items()}
    return row


def line_stats(line, events, raw):
    group = [e for e in events if e["子线"] == line]
    hist = [raw[e["编号"]] for e in group if e["编号"] in raw]
    tickets = [e for e in hist if e["carrier"] == "ticket"]
    cyc = [e for e in tickets if e["module_id"] == "MOD_PERIODIC_SCHEDULE"]
    dates = [datetime.fromisoformat(e["timestamp"]) for e in cyc]
    cadence = "无周期记录" if hist else "无历史记录"
    if dates:
        hours = [t.strftime("%H:%M") for t in dates]
        weekdays = all(t.weekday() < 5 for t in dates)
        cadence = (
            f"{len(dates)} 次" + ("工作日" if weekdays else "") + f"记录，{min(hours)}–{max(hours)}"
        )
    ops = [
        OPS[x["op"]]
        for e in hist
        for x in e["memory_events"]
        if x["op"] not in ("RECORD_OCCURRENCE", "IGNORE_NOISE", "UPSERT_CANDIDATE")
    ]
    return dict(
        线路=line,
        应用="、".join(dict.fromkeys(cn(e["app"]) + " · " + e["sub_service"] for e in hist))
        or ("域外诉求或闲聊" if line == "域外" else "本次请求"),
        单据=len(tickets),
        历史会话=len(hist) - len(tickets),
        当前会话=len(group) - len(hist),
        规律=cadence,
        记忆摘要="、".join(dict.fromkeys(ops)) or ("未记录偏好变化" if hist else "无历史记录"),
        依据=[e["node_id"] for e in cyc],
        异常=sum(e["run_status"] == "stalling" for e in tickets),
        交互=dict(
            Counter(
                f"{e['输入形态']} · {e['参考轮次']}轮" for e in group if e["类型"] != "网元单据"
            )
        ),
    )


def observed_paths(events, raw):
    paths = set()
    aliases = {
        "视频会议": "会议",
        "竞技手游": "游戏",
        "开直播推流": "开直播",
        "观看直播": "看直播",
        "视频点播": "视频",
    }

    def add(p):
        node = pt.NODES.get(p)
        if node and not node.get("子项") and node.get("状态") not in ("预留扩展", "待审核"):
            paths.add(p)

    for e in events:
        data = raw.get(e["编号"])
        services = (
            [data["sub_service"]] if data else [t["用途"] for a in e["参考动作"] for t in a["模板"]]
        )
        for service in services:
            add(
                "场景任务 / 业务与应用 / 意图生成体验保障 / 业务类型 / "
                + str(aliases.get(service, service))
            )
        if e["类型"] == "网元单据":
            continue
        mode = "半结构化表单" if e["输入形态"] == "半结构化" else "自然语言"
        if data:
            add("故事线 / 历史事件与证据 / 事件证据来源 / 仅对话 / 历史输入形态 / " + mode)
        else:
            add("意图表达 / 信息呈现 / 输入形态 / " + mode)
        add(
            "交互过程 / 交互轮数 / 会话长度 / "
            + {1: "单轮", 2: "双轮"}.get(e["参考轮次"], "三轮及以上")
        )
    return sorted(paths)


def convert(s, origin, changes):
    uid = s["persona_id"]
    hist = s["stage_a_events"]
    cases = s["stage_b_eval_cases"]
    raw = {e["node_id"]: e for e in hist}
    require(len(raw) == len(hist), uid)
    main = s["sample_factor_card"].get("primary_app") or (hist[0]["app"] if hist else None)
    main_service = s["sample_factor_card"].get("primary_sub_service")
    if not any((e["app"], e["sub_service"]) == (main, main_service) for e in hist):
        main_service = next((e["sub_service"] for e in hist if e["app"] == main), None)
    lines = {(main, main_service): "主线"} if hist else {}
    for e in hist:
        lines.setdefault((e["app"], e["sub_service"]), f"支线{len(lines)}")
    assignments = None
    if s.get("rebuilt"):
        from scripts.rebuilt_lines import history_line, request_line

        assignments = {k: history_line(e) for k, e in raw.items()}
    seen = {}
    events = []
    inputs = []
    mapped = []
    for i, e in enumerate(hist):
        line = (
            assignments[e["node_id"]]
            if assignments is not None
            else lines[e["app"], e["sub_service"]]
        )
        ev = history(e, line)
        if "branch" in e:
            b = e["branch"]
            ev.update(禁用证据=b["banned"], 历史阶段="历史期间", 记忆解决说明=b["title"])
            ev["参考动作"][-1].update(
                引用证据=b["refs"],
                模板=b["templates"],
                动作="交付" if b["templates"] else "记录偏好",
            )
        events.append(ev)
        if e["carrier"] == "ticket":
            continue
        case = _to_stage_b_case(uid, {"事件": hist}, ev, [])
        cid = uid + "_TH_" + e["node_id"].split("_")[-1]
        case.update(
            case_id=cid,
            partition=s["partition"],
            task_title=ev["题目设计用意"],
            subtype_cn=ev["题目设计用意"],
        )
        if "branch" in e:
            case.update(gold_evidence_node_ids=b["refs"], forbidden_evidence_node_ids=b["banned"])
        case["expected_gt"]["memory_operations"] = e["memory_events"]
        case["reference_action"]["source_turns"] = e["dialogue_turns"]
        mapped.append(case)
        seen[ev["编号"]] = cid
        vis = [x for x in hist[:i] if stamp(x) <= e["timestamp"]]
        inputs.append(session(uid, ev, cid, {"历史": vis}))
    for i, c in enumerate(cases, 1):
        contexts = current_inputs(s, c, changes)
        gt = c["gold_intent_template"] or {}
        key = (gt.get("app"), gt.get("sub_service"))
        if assignments is not None:
            line = request_line(c, raw)
        else:
            line = lines.get(key, "独立请求")
            lines.setdefault(key, line)
        ev = current(c, line, i)
        events.append(ev)
        c["session_event_id"] = ev["编号"]
        c["subline"] = ev["子线"]
        seen[ev["编号"]] = c["case_id"]
        inputs.append(session(uid, ev, c["case_id"], contexts))
    events.sort(key=lambda e: e["发生时刻"])
    sessions = [e for e in events if e["编号"] in seen]
    require(
        len(sessions) == len(inputs) == len(set(seen.values())) == len(cases) + len(mapped), uid
    )
    s["stage_b_eval_cases"] = cases + mapped
    for c in s["stage_b_eval_cases"]:
        row = next(x for x in inputs if x["题号"] == c["case_id"])
        c["visible_history_ids"] = [x["编号"] for x in row["可见历史"]]
        if "分阶段历史" in row:
            c["visible_history_by_stage"] = {
                k: [x["编号"] for x in v] for k, v in row["分阶段历史"].items()
            }
    byid = {c["case_id"]: c for c in cases}
    for row in s.get("evaluation_stream", []):
        cid = row["payload"].get("case_id")
        if cid in byid:
            row["payload"] = byid[cid]
    summary = []
    chains = []
    stages = []
    for e in sessions:
        key = e["编号"]
        cited = [k for a in e["参考动作"] for k in a["引用证据"]]
        label = e["评测能力"][0]
        summary.append(
            dict(
                event_id=key,
                event_type=e["类型"],
                subline=e["子线"],
                eval_category=e["类型"],
                primary_dim=label,
                cross_dims="、".join(e.get("记忆处理", [])),
                abilities=e["评测能力"],
                causal_titles=cited,
                memory_dep=e.get("记忆解决说明") or ("参考历史" if cited else "本次请求"),
                interaction_type=f"{e['参考轮次']}轮",
                input_modality=e["输入形态"],
                mount_stage=e.get("历史阶段", "历史期间"),
            )
        )
        if cited:
            chains.append(
                dict(
                    id=key,
                    period=e["发生时刻"][:10],
                    period_tag=e["历史阶段"],
                    abilities=e["评测能力"],
                    title=label,
                    arrangement=e["记忆解决说明"],
                    target_memories=["仅使用该请求所在阶段已可见的记录"],
                    source_nodes=[dict(id=k, label=k) for k in cited],
                    session_nodes=[key],
                )
            )
    for t in s["multi_point_snapshots"]:
        prefs = t["gold_memory_state"].get("semantic_memory", {}).get("preferences", [])
        node = t["node_id"]
        labels = list(dict.fromkeys(OPS[x["op"]] for x in raw[node]["memory_events"]))
        stages.append(
            dict(
                stage_title=ANCHORS.get(t["checkpoint_label"], "历史记录"),
                timestamp=t["timestamp"],
                cutoff_node=node,
                active_pref_count=sum(p["status"] == "active" for p in prefs.values()),
                active_prefs={
                    f"{cn(p['app'])} · {p['sub_service']} · {p.get('scope', '')}": "、".join(
                        str(v) + u
                        for k, u in (
                            ("resolution", "P"),
                            ("rtt_ms", "ms 时延"),
                            ("jitter_ms", "ms 抖动"),
                        )
                        if (v := p.get("kpi", {}).get(k)) is not None
                    )
                    or "已记录"
                    for p in prefs.values()
                    if p["status"] == "active"
                },
                detail="、".join(labels) or "查看此时的历史记录",
                badge="历史快照",
                source_nodes=[dict(id=node, label=node)],
                blocked_items=[],
                mounted_sessions=[
                    c["session_event_id"]
                    for c in cases
                    if c["checkpoint_anchor"] == t["checkpoint_label"]
                ],
            )
        )
    pb = overview_profile(s, lines, assignments)
    names = list(dict.fromkeys(lines.values()))
    if assignments is not None:
        names = sorted(
            {e["子线"] for e in events}, key=lambda name: (name != "主线", name == "域外", name)
        )
    s["source_factor_paths"] = s.get("factor_paths", [])
    s["factor_paths"] = []
    for line in names:
        line_paths = observed_paths([e for e in events if e["子线"] == line], raw)
        s["factor_paths"].extend(line_paths)
        for row in (pb["画像溯源"] or {}).get("子线证据", []):
            if row["子线"] == line:
                row["路径"] = line_paths
    s["factor_paths"] = sorted(set(s["factor_paths"]))
    if pb["画像溯源"]:
        deriv = s["profile"].setdefault("profile_derivation", {})
        deriv["match_trace"] = pb["画像溯源"]
        deriv["independent_base_attributes"] = {"six_dim_demand": {}}
    n = sum(e["carrier"] == "ticket" for e in hist)
    stream = dict(
        story_id=uid,
        story_name=(cn(main) + " · " if main else "")
        + f"{len(mapped)} 段历史会话 · {len(cases)} 段当前会话",
        legacy_source=origin,
        persona_summary=pb,
        planning_paths=s.get("factor_paths", []),
        story_overview=[
            line_stats(line, events, raw)
            for line in names
            if any(x["子线"] == line for x in events)
        ],
        history_count=len(hist),
        ticket_count=n,
        ticket_ratio=n / len(hist) if hist else None,
        events=events,
        session_cases=seen,
        session_summary=summary,
        causal_chains=chains,
        evolution_stages=stages,
        session_checks=[],
        memory_timeline=[],
    )
    s["dynamic_stream"] = stream
    verify(s, inputs)
    return inputs


def verify(s, inputs):
    """以原始单据、会话和检查点为准，独立核对逐会话输入，拒绝遗漏和串题。"""
    history = s["stage_a_events"]
    stream = s["dynamic_stream"]
    events = {e["编号"]: e for e in stream["events"]}
    rows_by_id = {row["题号"]: row for row in inputs}
    require(len(rows_by_id) == len(s["stage_b_eval_cases"]) == len(inputs), s["persona_id"])
    require(len(events) == len(stream["events"]), s["persona_id"])
    slots = {a["checkpoint_label"]: a["node_id"] for a in s["multi_point_snapshots"]}
    for source in history:
        ev = events[source["node_id"]]
        if source["carrier"] == "ticket":
            require(
                ev["内容"]["ticket_id"] == source["ticket_payload"]["record_id"], source["node_id"]
            )
        else:
            require(
                [t["内容"] for t in ev["参考对话"]]
                == [t["content"] for t in source["dialogue_turns"]],
                source["node_id"],
            )
    for c in s["stage_b_eval_cases"]:
        cid = c["case_id"]
        r = rows_by_id[cid]
        ev = events[r["会话"]]
        require(r["故事线"] == s["persona_id"] and stream["session_cases"][r["会话"]] == cid, cid)
        require(r["时间"] == c["query_timestamp"] and r["首轮输入"] == ev["内容"], cid)
        require(len(ev["参考动作"]) == ev["参考轮次"], cid)
        require(c["visible_history_ids"] == [e["编号"] for e in r["可见历史"]], cid)
        require(
            len(ev["参考对话"]) == 0
            if ev["类型"] == "当前会话"
            else len(ev["参考对话"]) == 2 * ev["参考轮次"],
            cid,
        )
        require(
            c["gold_evidence_node_ids"] == [k for a in ev["参考动作"] for k in a["引用证据"]], cid
        )
        require(
            not any(
                k in r
                for k in ("参考动作", "参考对话", "禁用证据", "预期记忆变化", "动态模拟提示词")
            ),
            cid,
        )
        require(set(c["gold_evidence_node_ids"]).isdisjoint(c["forbidden_evidence_node_ids"]), cid)
        require(set(c["gold_evidence_node_ids"]) <= {x["编号"] for x in r["可见历史"]}, cid)
        for key in c.get("e4_stage_pair") or [c["checkpoint_anchor"]]:
            visible = r.get("分阶段历史", {}).get(key, r["可见历史"])
            allowed = []
            for old in history:
                if old["node_id"] == r["会话"]:
                    break
                if stamp(old) <= r["时间"]:
                    allowed.append(public(old))
                if old["node_id"] == slots.get(key):
                    break
            require(visible == allowed, cid + " 历史范围与原快照不一致")
        require(
            all(row["编号"] != r["会话"] and row["类型"] != "当前会话" for row in r["可见历史"]),
            cid,
        )
    require(
        all(p in pt.NODES and not pt.NODES[p].get("子项") for p in stream["planning_paths"]),
        s["persona_id"],
    )
    for stat in stream["story_overview"]:
        group = [ev for ev in events.values() if ev["子线"] == stat["线路"]]
        require(len(group) == stat["单据"] + stat["历史会话"] + stat["当前会话"], s["persona_id"])
        for node in stat["依据"]:
            require(
                events[node]["子线"] == stat["线路"] and events[node]["类型"] == "网元单据", node
            )


def build(source, output):
    name = output.name
    changes = []
    packages = {}
    inputs = []
    plans = []
    counts = Counter()
    histories = 0
    ids = set()
    uids = set()
    for path in source:
        prefix = "B" + path.name.split("_")[1] + "_" if len(source) > 1 else ""
        dump(
            output / "read_only_env" / "source_rules" / (path.name + ".json"),
            load(path / "read_only_env/rag_rules.json"),
        )
        for uid, pkg in load(path / "read_only_env/user_packages.json").items():
            packages[prefix + uid] = rename(pkg, uid, prefix)
        for p in load(path / "user_plans.json"):
            plans.append(rename(p, p["persona_id"], prefix))
    for part in SPLITS:
        samples = []
        public_rows = []
        for path in source:
            prefix = "B" + path.name.split("_")[1] + "_" if len(source) > 1 else ""
            raw_inputs = {r["persona_id"]: r for r in rows(path / f"agent_inputs/{part}.jsonl")}
            for original in rows(path / f"eval_ground_truth/{part}.jsonl"):
                key = original["persona_id"]
                sample = rename(original, key, prefix)
                uid = sample["persona_id"]
                require(uid not in uids and uid in packages and sample["partition"] == part, uid)
                uids.add(uid)
                histories += len(sample["stage_a_events"])
                new = convert(sample, path.name, changes)
                for row in new:
                    require(row["题号"] not in ids, row["题号"])
                    ids.add(row["题号"])
                for entry in new:
                    entry["规则来源"] = path.name
                inputs.extend(new)
                samples.append(sample)
                public_rows.append(rename(raw_inputs[key], key, prefix))
        if samples:
            counts[part] = len(samples)
            dump(output / f"eval_ground_truth/{part}.jsonl", samples, True)
            dump(output / f"agent_inputs/{part}.jsonl", public_rows, True)
    cfg = source[-1]
    dump(output / "read_only_env/user_packages.json", packages)
    dump(output / "user_plans.json", plans)
    dump(output / "session_inputs.jsonl", inputs, True)
    for rel in ["resolved_config.json", "read_only_env/rag_rules.json"]:
        shutil.copyfile(cfg / rel, output / rel)
    now = datetime.now(timezone.utc).isoformat()
    base = dict(
        run_id=name,
        created_at_utc=now,
        total_users=len(uids),
        total_sessions=len(inputs),
        split_user_counts=counts,
    )
    digest = dict(
        **base,
        history_count=histories,
        source_runs=[p.name for p in source],
        original_cases=sum(len(all_cases(p)) for p in source),
        evidence_repairs=changes,
        migration_checked=True,
        added_history_sessions=len(inputs) - sum(len(all_cases(p)) for p in source),
        rule_lookup="read_only_env/source_rules/{规则来源}.json",
        all_passed=False,
        review_only=True,
        note="历史会话保留原对话。原题仅有首轮及交互规则，按快照独立执行，不串联回写。未通过新版全量回放前仅供复核。",
    )
    dump(output / "qc_report.json", digest)
    dump(output / "run_summary.json", digest)
    dump(
        output / "manifest.json",
        dict(
            **base,
            schema_version="legacy-review-1",
            review_only=True,
            source_runs=digest["source_runs"],
        ),
    )
    return digest


def all_cases(path):
    return [
        c
        for sp in SPLITS
        for s in rows(path / f"eval_ground_truth/{sp}.jsonl")
        for c in s["stage_b_eval_cases"]
    ]


def main():
    paths = [next(RUNS.glob(f"batch_0{i}_*")) for i in range(1, 8)]
    batches = {f"review_batch_0{i}": [paths[i - 1]] for i in range(4, 8)}
    batches["review_demo_01_03"] = paths[:3]
    with TemporaryDirectory(dir=RUNS) as work:
        for name, sources in batches.items():
            report = build(sources, Path(work) / name)
            print(  # noqa: T201
                name,
                report["total_users"],
                report["total_sessions"],
                len(report["evidence_repairs"]),
            )
        for name in batches:
            target = RUNS / name
            if target.exists():
                require(
                    load(target / "manifest.json").get("schema_version") == "legacy-review-1", name
                )
            shutil.copytree(Path(work) / name, target, dirs_exist_ok=True)


if __name__ == "__main__":
    main()
