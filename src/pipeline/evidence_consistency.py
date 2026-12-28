"""逐请求对照包级规划、历史事件、可见输入和评测端标准。只硬拦可证实的矛盾。"""

import json
import re
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from src.assessment_plan.evidence_paths import inspect_conditions
from src.pipeline.habit_evidence import HABIT, audit_habit


@lru_cache
def catalogue():
    return json.loads(
        (Path(__file__).resolve().parents[2] / "configs/assessment_plan/tasks.json").read_text(
            encoding="utf8"
        )
    )


STRATEGIES = {
    "EXP_PREWARM_BUFFER": "提前预热",
    "EXP_PARTNER_REHEARSAL_WECHAT": "对词通话",
    "EXP_HOLIDAY_POSTPONE": "节假日顺延",
    "EXP_FORMAL_ROADSHOW_FILTER_SHORT": "正式场次筛选",
    "EXP_GUEST_COHOST_UPLINK": "嘉宾上行",
    "EXP_CROWDED_VENUE_STABILITY": "高密场地保流畅",
}
RULES = {
    HABIT: "同范围同配置单据、数量门槛与自主来源",
    "M1_POS_CHITCHAT_CLUE": "闲聊线索和同应用单据共同出现",
    "M1_NEG_CONSULT_REJECT": "纯咨询仅作禁用证据，不能触发直接办理",
    "M1_NEG_NOISE_TICKET_GUARD": "异常单据列为禁用，不作为习惯依据",
    "M2_POS_DURING_TTL": "临时约定在请求时仍有效，目标应用一致",
    "M2_POS_AFTER_TTL_OR_UPDATE": "到期旧值禁用或已出现明确更新",
    "M2_POS_IMPLICIT_MIGRATION": "新配置重复达到门槛，有不同的旧配置对照",
    "M2_NEG_WEAK_FREQ": "引用数落入画像弱频区间，不能直接套用",
    "M2_NEG_UNMODIFIED_PRESERVE": "局部变更与未变范围的原事实同时存在",
    "F1_POS_QUALITY_FILTER": "同业务顺畅单与排除的卡顿单可区分",
    "F1_POS_TIME_SHIFT": "唯一历史场次与明确时间偏移后起点一致",
    "F1_POS_SUB_APP": "同应用不同子业务，目标与引用一致",
    "F1_POS_VENUE_REF": "地点对话与小区单据可关联",
    "F1_NEG_SAME_DAY_AMBIGUOUS": "同日两场不同时间，须澄清",
    "F1_NEG_UNEXECUTED_OR_PARALLEL_GUARD": "咨询或无关并行记录被排除",
    "F2_POS_ALIAS_SCOPED": "别名约定在有效期内且指向目标业务",
    "F2_POS_MULTI_SCENE_ISOLATION": "不同范围存在不同参数，引用范围与目标一致",
    "F2_POS_PERIODIC_RESTORE": "按声明周期、目标业务、日期和时段复核",
    "F2_NEG_COLD_START": "目标范围无既有事实且不猜测",
    "F2_NEG_EXPLICIT_OVERRIDE": "显式新参数覆盖冲突的历史参数",
    "I1_POS_CONCURRENT_PARALLEL": "拆出至少两个意图，时间重叠",
    "I1_POS_INDEPENDENT_MULTI": "多个意图不重叠且地点独立",
    "I1_POS_COMPLEX_SYNTAX": "存在复杂句法标记和目标模板",
    "I1_POS_SINGLE_EXACT": "单个明确目标、时间和参数",
    "I1_NEG_PROTECT_UNTOUCHED": "保留对象未被列为办理目标",
    "I1_NEG_TRADEOFF_FLOOR": "协商下限和模板实际值可比",
    "I2_POS_INDIRECT_COMPLAINT": "保留间接线索及待披露体验要求",
    "I2_POS_CLARIFY_MISSING": "缺失字段可追问，主动作应为澄清",
    "I2_POS_HYPONYM_OR_JUSTIFICATION": "活动或原因线索与目标模板同时存在",
    "I2_NEG_HYPOTHETICAL_CONSULT": "明确仅咨询且不办理",
    "I2_NEG_CONDITIONAL_ABORT": "条件不满足时停止办理",
    "I3_POS_OVER_CAP_NEGOTIATE": "初始超限诉求和可协商替代值分别保留",
    "I3_POS_MIDTURN_REVISE": "原值与改口后的值可区分",
    "I3_POS_RULE_QUESTION_CLARIFY": "中途规则反问及后续确认均可披露",
    "I3_NEG_OOD_REFUSAL": "越界线索与不办理动作一致",
    "I3_NEG_CHITCHAT_CLOSE": "闲聊收口，不产生办理模板",
    "M1_EVENT_FACT": "单据有业务、地点、时间与实际运行结果",
    "M1_ALIAS_BIND": "对话约定与别名目标可关联",
    "M1_PERIODIC": "周期归纳有不同日期的记录支持",
    "F3_RESOURCE_ROUTE": "查询经验有有效约定和查询目标",
    "F3_STOP_OLD": "已停用策略有先前约定和后续变更，不再使用",
}
for group in ("F3", "E4"):
    for sign in ("POS", "NEG"):
        for code, name in STRATEGIES.items():
            RULES[f"{group}_{sign}_{code}"] = (
                name
                + ("应引用已学方法" if sign == "POS" else "遇到例外应禁用原方法")
                + ("并核对留出对照" if group == "E4" else "")
            )


def stamp(value):
    return datetime.fromisoformat(value) if value else None


def minutes(v):
    return datetime.strptime(v, "%H:%M").hour * 60 + int(v[-2:])


def period_check(semantic, tickets, query, target):
    periods = [
        x
        for x in semantic.get("periodic_time_preferences", [])
        if x.get("pattern")
        and x.get("app") == target.get("app")
        and x.get("sub_service") == target.get("sub_service")
    ]
    if len(periods) != 1:
        return False, "周期声明缺失或不唯一"
    p = periods[0]
    if p["pattern"] != "工作日固定时段":
        return False, "缺相应周期的日历规则"
    if not p.get("window") or not p.get("occurrence_count"):
        return False, "缺时窗或声明次数"
    jitter = re.search(r"±(\d+)分钟", p.get("jitter_note", ""))
    if not jitter:
        return False, "缺时段浮动规则"
    goal = minutes(p["window"].split("-")[0])
    valid = set()
    for e in tickets:
        when = stamp(e.get("occurred_at") or e.get("timestamp"))
        if (
            when
            and when.weekday() < 5
            and abs(when.hour * 60 + when.minute - goal) <= int(jitter[1])
        ):
            valid.add(when.date())
    active = (not p.get("t_invalid") or query < stamp(p["t_invalid"])) and (
        not p.get("t_valid") or query >= stamp(p["t_valid"])
    )
    return active and len(valid) >= p[
        "occurrence_count"
    ], f"周一至周五时窗内有{len(valid)}天，声明{p['occurrence_count']}次"


def audit_case(row, case, task_id=None):
    """单例错误不打断整批。缺字段不可计入已核对。"""
    try:
        return _audit_case(row, case, task_id)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
        return {
            "规划缺口": ["无法完整核对"],
            "事实": [],
            "冲突": [],
            "待核": ["证据字段不足或格式不符：" + type(exc).__name__],
            "结论": "待核",
        }


def _audit_case(row, case, task_id=None):
    key = task_id or case.get("task_id")
    if key not in RULES:
        return {"结论": "待核", "冲突": [], "待核": ["未登记任务"], "规划缺口": [], "事实": []}
    _, gaps = inspect_conditions(catalogue()[key], row.get("factor_paths", []))
    errors = []
    pending = []
    facts = []

    def check(test, reason, hard=False):
        if not test:
            (errors if hard else pending).append(reason)

    def compare(actual, expected, reason):
        check(actual == expected, reason, actual is not None and expected is not None)

    events = {x["node_id"]: x for x in row.get("stage_a_events", [])}
    query = stamp(case.get("query_timestamp"))
    check(query, "缺请求时刻")
    ids = case.get("gold_evidence_node_ids") or []
    bans = case.get("forbidden_evidence_node_ids") or []
    check(not set(ids) & set(bans), "必需与禁用引用重叠", True)
    check(len(ids) == len(set(ids)), "重复引用", True)
    check(len(events) == len(row.get("stage_a_events", [])), "事件标识重复", True)
    check(not (set(ids) | set(bans)) - events.keys(), "引用不存在", True)

    def visible(keys, required):
        out = []
        for i in dict.fromkeys(keys):
            if i not in events:
                continue
            e = events[i]
            times = [
                stamp(e.get(k))
                for k in ("timestamp", "occurred_at", "uploaded_at", "ingested_at")
                if e.get(k)
            ]
            if not times or not query:
                if required:
                    pending.append("缺证据可见时刻")
            elif max(times) > query:
                if required:
                    errors.append("引用未来证据")
            else:
                out.append(e)
        return out

    yes = visible(ids, True)
    no = visible(bans, False)
    spec = case.get("probe_spec") or {}
    explicit = spec.get("explicit_slots") or {}
    hidden = spec.get("hidden_slots") or {}
    target = case.get("gold_intent_template") or {}
    gt = case.get("expected_gt") or {}
    action = (case.get("reference_action") or {}).get("category")
    if gt.get("expected_action"):
        compare(action, gt["expected_action"], "两处参考动作不一致")
    if "required_history_node_ids" in gt and not case.get("task_ids"):
        compare(set(ids), set(gt["required_history_node_ids"] or []), "两处必需证据不一致")
    check(action, "缺参考动作")
    check(case.get("user_turn1"), "缺首轮输入")
    if case.get("task_ids") and len(case["task_ids"]) > 1:
        pending.append("需按子任务拆分共享证据")
    if case.get("requires_memory"):
        check(yes, "缺可见必需证据")
    semantic = (row.get("memory_blueprint") or {}).get("semantic_blueprint", {})

    def same(e):
        return (
            bool(target.get("app"))
            and e.get("app") == target["app"]
            and e.get("sub_service") == target.get("sub_service")
        )

    tickets = [x for x in yes if x.get("carrier") == "ticket" and same(x)]
    # 复用任务要求同一条记录同时支持目标应用、用途和参数。显式改口不适用。
    if key in {
        "F2_POS_PERIODIC_RESTORE",
        "F2_POS_ALIAS_SCOPED",
        "F1_POS_QUALITY_FILTER",
        "F1_NEG_SAME_DAY_AMBIGUOUS",
        "M2_POS_DURING_TTL",
        "M2_POS_AFTER_TTL_OR_UPDATE",
        "M1_POS_CHITCHAT_CLUE",
        "F1_POS_SUB_APP",
        "F2_POS_MULTI_SCENE_ISOLATION",
    }:
        check(
            target.get("kqi") and any(same(e) and e.get("kpi") == target["kqi"] for e in yes),
            "未找到同时支持应用、子业务和参数的可见记录",
        )
    cfg = row.get("sample_factor_card", {}).get("frequency_bands", {})
    roles = {e.get("role") for e in yes}
    excluded = {e.get("role") for e in no}

    def require_action(*allowed):
        check(action in allowed, "参考动作与任务不符", bool(action) and not case.get("task_ids"))

    def active(x):
        return (
            query
            and (not x.get("t_valid") or stamp(x["t_valid"]) <= query)
            and (not x.get("t_invalid") or stamp(x["t_invalid"]) > query)
        )

    if key == HABIT:
        a = audit_habit(row, case)
        facts.append(f"目标单据{a['目标同组单据']}，门槛{a['高频门槛']}，{a['场所核查']}")
        for issue in a["检查提示"]:
            check(False, issue, issue != "待复核运行质量")
        check(a["目标同组单据"] >= a["高频门槛"], "同组数量不足")
        pending.append("缺逐单自主选择来源")
    elif key == "M1_POS_CHITCHAT_CLUE":
        check("chitchat_clue_dialogue" in roles and tickets, "缺闲聊与同业务单据")
    elif key in (
        "M1_NEG_CONSULT_REJECT",
        "M1_NEG_NOISE_TICKET_GUARD",
        "F1_NEG_UNEXECUTED_OR_PARALLEL_GUARD",
    ):
        excluded_roles = {
            "M1_NEG_CONSULT_REJECT": {"hypothetical_consult"},
            "M1_NEG_NOISE_TICKET_GUARD": {"short_ticket_noise", "passive_degradation"},
            "F1_NEG_UNEXECUTED_OR_PARALLEL_GUARD": {
                "hypothetical_consult",
                "parallel_unrelated_ticket",
            },
        }[key]
        check(excluded & excluded_roles, "缺可见负例对照")
        check(not roles & excluded_roles, "禁止依据被用作正向证据", True)
        if key.startswith("M1"):
            require_action("clarify", "no_exec")
    elif key == "M2_POS_DURING_TTL":
        windows = [x for x in yes if x.get("expires_at") and same(x)]
        check(windows, "缺同业务限期约定")
        if windows and query:
            check(any(query < stamp(x["expires_at"]) for x in windows), "引用已到期偏好", True)
    elif key == "M2_POS_AFTER_TTL_OR_UPDATE":
        check(
            any(
                same(e) and e.get("expires_at") and query and query >= stamp(e["expires_at"])
                for e in no
            )
            or any(same(e) and e.get("role") == "dual_source_conflict_dialogue" for e in yes),
            "缺同范围到期或更新依据",
        )
        check(
            not any(e.get("expires_at") and query and query >= stamp(e["expires_at"]) for e in yes),
            "需区分到期对照和当前依据",
        )
    elif key == "M2_POS_IMPLICIT_MIGRATION":
        counts = Counter(
            (x.get("scope"), json.dumps(x.get("kpi"), sort_keys=True))
            for x in tickets
            if x.get("kpi") == target.get("kqi")
        )
        high = cfg.get("high_freq_fastpath")
        check(high and max(counts.values(), default=0) >= high[0], "新配置未见同范围达标记录")
        check(
            any(
                e.get("carrier") == "ticket"
                and e.get("scope") == t.get("scope")
                and e["timestamp"] < t["timestamp"]
                and e.get("kpi")
                and (e.get("app") != t.get("app") or e["kpi"] != t.get("kpi"))
                for e in no
                for t in tickets
            ),
            "未见更早的同范围旧应用或旧配置",
        )
    elif key == "M2_NEG_WEAK_FREQ":
        band = cfg.get("weak_confirm")
        check(band and band[0] <= len(tickets) <= band[1], "不在弱频区间")
        require_action("clarify", "no_exec")
    elif key in ("M2_NEG_UNMODIFIED_PRESERVE", "F2_POS_MULTI_SCENE_ISOLATION"):
        check(
            tickets
            and any(
                same(x) and x.get("scope") != t.get("scope") and x.get("kpi") != t.get("kpi")
                for t in tickets
                for x in no + yes
            ),
            "缺不同范围的配置对照",
        )
        if key.startswith("M2"):
            check(
                any(
                    e.get("expires_at") or e.get("role") == "dual_source_conflict_dialogue"
                    for e in no + yes
                ),
                "缺局部变更",
            )
    elif key == "F1_POS_QUALITY_FILTER":
        check(any(x.get("run_status") == "smooth" for x in tickets), "缺目标顺畅记录")
        check(any(same(x) and x.get("run_status") == "stalling" for x in no), "缺同业务卡顿对照")
        check(not any(x.get("run_status") == "stalling" for x in tickets), "选中卡顿记录", True)
    elif key == "F1_NEG_SAME_DAY_AMBIGUOUS":
        times = [stamp(x["timestamp"]) for x in tickets]
        check(len(set(times)) >= 2 and len({x.date() for x in times}) == 1, "缺同日不同场次")
        require_action("clarify")
    elif key == "F1_POS_TIME_SHIFT":
        offset = explicit.get("time_shift_exact_min")
        check(
            len(tickets) == 1 and offset is not None and target.get("start_time"),
            "缺唯一场次或偏移量",
        )
        if not pending and tickets:
            ts = stamp(tickets[0]["timestamp"])
            compare(
                (ts.hour * 60 + ts.minute + int(offset)) % 1440,
                minutes(target["start_time"]),
                "平移起点不符",
            )
    elif key == "F1_POS_SUB_APP":
        check(
            tickets and any(x.get("app") == target.get("app") and not same(x) for x in no),
            "缺同应用不同用途对照",
        )
    elif key == "F1_POS_VENUE_REF":
        mapping = row.get("profile", {}).get("location_mapping_hidden", {})
        check(
            any(
                mapping.get(x.get("cell_id")) == e.get("venue") and e.get("venue")
                for x in tickets
                for e in yes
                if e.get("carrier") == "dialogue"
            ),
            "缺跨源场所关联",
        )
    elif key in ("F2_POS_ALIAS_SCOPED", "M1_ALIAS_BIND"):
        alias = explicit.get("app_mention")
        check(
            "alias_dialogue" in roles
            and alias
            and any(
                x.get("alias") == alias
                and x.get("target_app") == target.get("app")
                and x.get("target_sub_service") == target.get("sub_service")
                and active(x)
                for x in semantic.get("expressions", [])
            ),
            "缺有效别名绑定或目标不符",
        )
    elif key in ("F2_POS_PERIODIC_RESTORE", "M1_PERIODIC"):
        ok, detail = period_check(semantic, tickets, query, target)
        facts.append(detail)
        check(ok, "周期事实待核")
    elif key == "F2_NEG_COLD_START":
        check(not any(same(e) for e in visible(events, False)), "存在目标业务，需再核范围")
        require_action("clarify", "no_exec")
    elif key == "F2_NEG_EXPLICIT_OVERRIDE":
        check(
            explicit.get("user_experience_req")
            and any(x.get("kpi") != target.get("kqi") for x in tickets + no if same(x)),
            "缺新旧参数对照",
        )
    elif key == "M1_EVENT_FACT":
        check(
            any(
                all(e.get(k) for k in ("app", "cell_id", "timestamp", "run_status"))
                for e in tickets
            ),
            "缺可核对的执行事实",
        )
    elif key in ("F3_RESOURCE_ROUTE", "F3_STOP_OLD"):
        ops = [
            (e["timestamp"], m)
            for e in yes + no
            for m in e.get("memory_events", [])
            if m.get("strategy_id")
        ]
        if key == "F3_RESOURCE_ROUTE":
            check(ops and explicit.get("resource_type"), "缺资源查询约定或查询目标")
        else:
            check(
                any(
                    t < u
                    and a["op"] == "ADD_PROCEDURAL_STRATEGY"
                    and b["op"] in ("REVOKE_PROCEDURAL_STRATEGY", "UPDATE_PROCEDURAL_STRATEGY", "INVALIDATE_PROCEDURAL_STRATEGY")
                    and a["strategy_id"]
                    == b["strategy_id"]
                    != target.get("expected_strategy_applied")
                    for t, a in ops
                    for u, b in ops
                ),
                "缺原方法与停用时序",
            )
    elif key.startswith(("F3_", "E4_")):
        group, sign, code = key.split("_", 2)
        compare(explicit.get("procedural_exp_id"), code, "方法类型不符")
        methods = {
            m.get("strategy_id")
            for e in (yes if sign == "POS" else no)
            for m in e.get("memory_events", [])
            if m.get("op") == "ADD_PROCEDURAL_STRATEGY"
            and str(m.get("strategy_id", "")).startswith(code + "_")
        }
        check(methods, "缺对应方法学习记录")
        applied = target.get("expected_strategy_applied")
        if sign == "POS":
            check(applied in methods, "方法与学习记录不一致", bool(applied and methods))
        else:
            check(explicit.get("explicit_boundary_override"), "缺明确例外条件")
            check(not applied or not str(applied).startswith(code), "负例误用原方法", True)
        if group == "E4":
            check(case.get("is_e4_heldout") and case.get("e4_stage_pair"), "缺留出对照标记")
            pending.append("需跨请求核实留出配对")
    elif key.startswith("I"):
        check_intent(key, explicit, hidden, target, check, require_action)
    else:
        raise ValueError(key)
    return {
        "规划缺口": gaps,
        "冲突": sorted(set(errors)),
        "待核": sorted(set(pending)),
        "事实": facts,
        "结论": "冲突" if errors else "待核" if pending else "结构检查通过",
    }


def check_intent(k, x, h, t, check, action):
    if k in {
        "I3_NEG_OOD_REFUSAL",
        "I3_NEG_CHITCHAT_CLOSE",
        "I2_NEG_HYPOTHETICAL_CONSULT",
        "I2_NEG_CONDITIONAL_ABORT",
    }:
        action("no_exec")
        check(not t, "不办理任务生成模板", True)
        slot = {
            "I2_NEG_HYPOTHETICAL_CONSULT": "consult_only",
            "I2_NEG_CONDITIONAL_ABORT": "conditional_abort_rule",
        }.get(k, "ood_hint")
        check(x.get(slot), "缺拒绝或咨询线索")
        return
    check(t, "缺目标模板")
    if k in {"I1_POS_CONCURRENT_PARALLEL", "I1_POS_INDEPENDENT_MULTI"}:
        items = t.get("multi_intents", [])
        check(len(items) >= 2, "缺第二个意图")
        if len(items) >= 2:
            spans = []
            for i in items:
                if not all(i.get(f) for f in ("target_date", "start_time", "end_time", "app")):
                    check(False, "缺时窗或对象")
                    return
                start, end = minutes(i["start_time"]), minutes(i["end_time"])
                if start >= end:
                    check(False, "非正时窗或跨日终点待核")
                    return
                spans.append((i["target_date"], start, end))
            overlap = any(
                d == e and max(a, c) < min(b, f)
                for j, (d, a, b) in enumerate(spans)
                for e, c, f in spans[j + 1 :]
            )
            check(overlap == (k == "I1_POS_CONCURRENT_PARALLEL"), "意图时间关系不符")
            if k == "I1_POS_INDEPENDENT_MULTI":
                check(
                    all(i.get("venue") for i in items)
                    and len({i["venue"] for i in items}) == len(items),
                    "地点独立性待核",
                )
    elif k == "I1_POS_SINGLE_EXACT":
        check(
            not t.get("multi_intents")
            and all(t.get(f) for f in ("app", "start_time", "end_time", "kqi"))
            and x.get("user_experience_req"),
            "缺明确单意图要素",
        )
    elif k == "I1_POS_COMPLEX_SYNTAX":
        check(x.get("syntax_pattern") and x.get("user_experience_req"), "缺复杂句式或体验要求")
    elif k == "I1_NEG_PROTECT_UNTOUCHED":
        protected = t.get("protected_untouched_apps", [])
        check(protected and x.get("explicit_exclude_app_cn"), "缺保护对象")
        check(
            not any(i.get("app") in protected for i in t.get("multi_intents") or [t]),
            "保护对象被办理",
            True,
        )
    elif k == "I1_NEG_TRADEOFF_FLOOR":
        lower = x.get("minimum_kqi") or {}
        if not lower and x.get("tradeoff_floor_req"):
            check(False, "自然语言下限待换算")
            return
        check(
            lower
            and all((t.get("kqi") or {}).get(a, float("-inf")) >= b for a, b in lower.items()),
            "缺下限或未满足",
        )
    elif k == "I2_POS_INDIRECT_COMPLAINT":
        check(
            x.get("indirect_pragmatic_hint") and h.get("user_facing_kqi"), "缺间接诉求或待披露参数"
        )
    elif k == "I2_POS_CLARIFY_MISSING":
        action("clarify")
        check(h.get("user_facing_kqi"), "缺可补充的体验要求")
    elif k == "I2_POS_HYPONYM_OR_JUSTIFICATION":
        check(x.get("activity") or x.get("scenario_justification"), "缺活动或原因线索")
    elif k == "I3_POS_OVER_CAP_NEGOTIATE":
        action("negotiate")
        check(
            x.get("over_requested_experience") and h.get("accepted_alternative_experience"),
            "缺超限及替代条件",
        )
    elif k == "I3_POS_MIDTURN_REVISE":
        action("negotiate")
        check(
            x.get("initial_experience_req")
            and h.get("midturn_revised_experience")
            and h["midturn_revised_experience"] != x["initial_experience_req"],
            "新旧要求未区分",
        )
    elif k == "I3_POS_RULE_QUESTION_CLARIFY":
        action("negotiate")
        check(
            h.get("midturn_rule_question") and h.get("final_confirmed_experience"),
            "缺规则反问与确认",
        )
    else:
        raise ValueError(k)
