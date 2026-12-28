"""用独立用途限定支线偏好，避免用短时干扰单据凑支线数量。"""

from datetime import datetime
from random import Random
from scripts.generate_dynamic_batch5 import _build_canonical_tpl
from scripts.migrate_review_batches import require

TOPICS = {
    "tencentmeeting": ("会议", ["读书会", "小组例会", "项目复盘"]),
    "dingtalk_meeting": ("会议", ["组内分享", "远程培训", "线上研讨"]),
    "youku_vod": ("视频", ["晚间追剧", "周末电影", "看纪录片"]),
    "bilibili_vod": ("视频", ["看教程", "跟练瑜伽", "看课程回放"]),
    "douyin_live": ("开直播", ["直播答疑", "户外开播", "才艺直播"]),
    "huya_live": ("开直播", ["游戏实况直播", "比赛解说直播", "开播测试"]),
}


def expand(s, rules, answers):
    hist = s["stage_a_events"]
    if not hist:
        return
    uid = s["persona_id"]
    rng = Random(uid)
    profile = s["profile"]
    card = s["sample_factor_card"]
    count = {"主线+1条支线": 1, "主线+2条支线": 2}[card["topology"]]
    # 新的偏好只适用于明确命名的用途，不改变通用偏好及原有探测任务的证据。
    card.setdefault("primary_app", hist[0]["app"])
    excluded = {card["primary_app"]} | {e["app"] for e in hist}
    for c in s["stage_b_eval_cases"]:
        t = c.get("gold_intent_template") or {}
        excluded.update(x.get("app") for x in t.get("multi_intents") or [t])
    choices = sorted(
        (a for a in TOPICS if a != card["primary_app"]),
        key=lambda a: (
            a in excluded,
            a not in profile["original_apps"],
            a not in profile["dominant_apps"],
            rng.random(),
        ),
    )
    first, last = [datetime.fromisoformat(e["timestamp"]) for e in (hist[0], hist[-1])]
    extra = []
    for i, app in enumerate(choices[:count], 1):
        service, topics = TOPICS[app]
        topic = rng.choice(topics)
        scope = f"{app}|{service}|专项_{topic}"
        line = f"支线{i}"
        prefix = f"{uid}_B{i}"
        original, final = rng.sample(
            [25, 30]
            if profile["package_tier"] == "super_vip" and service == "开直播"
            else ([30, 40] if profile["package_tier"] == "super_vip" else [30, 40, 50]),
            2,
        )
        update = rng.choice([True, False])
        positions = [0.14, 0.47, 0.74] if update else [0.22, 0.68]
        for j, pos in enumerate(positions, 1):
            at = (
                first + (last - first) * (pos + 0.08 * (i - 1) + rng.uniform(-0.02, 0.02))
            ).replace(second=0, microsecond=0)
            at = at.replace(hour=rng.randint(9, 18), minute=rng.choice([5, 15, 35, 45]))
            require(first < at < last, uid)
            ts = str(at)
            node = prefix + str(j)
            hour = rng.choice([19, 20, 21])
            start, end = f"{hour}:00", f"{hour + 1}:00"
            rtt = original if j == 1 or not update else final
            tpl = _build_canonical_tpl(
                rules,
                profile["package_tier"],
                app_id=app,
                sub_service=service,
                target_date=ts[:10],
                start_time=start,
                end_time=end,
                resolution=720,
                rtt_ms=rtt,
            ).model_dump()
            require(tpl["参数"]["rtt_ms"] == rtt and tpl["参数"]["resolution"] == 720, uid)
            name = tpl["对象"]
            specs = f"720P、时延不超过{rtt}毫秒"
            recall = j == len(positions)
            refs, banned = [], []
            if recall:
                title = "按最新约定补全参数，排除旧值" if update else "按指定用途召回约定"
                refs = [prefix + str(j - 1)]
                banned = [prefix + "1"] if update else []
                user = rng.choice(
                    [
                        f"今天{start}到{end}用{name}{topic}，按咱们上次定的规格来。",
                        f"{topic}还是用{name}，今晚{hour}点开始，一个小时。保障要求照旧。",
                    ]
                )
                reply = f"已生成{name}的保障意图方案，今天{start}至{end}，{specs}。"
                ops = []
            else:
                title = "更新指定用途的偏好" if j == 2 else "记住指定用途的偏好"
                user = (
                    f"{name}的{topic}以后改成{specs}，之前那套就不用了。"
                    if j == 2
                    else f"以后用{name}{topic}，请记住我想要{specs}。只限这个用途，今天不用安排。"
                )
                reply = f"记下了，{name}的{topic}按{specs}，其他用途不变。"
                ops = [dict(op="SET_ACTIVE_PREF", key=scope, ts=ts, kpi=tpl["参数"])]
            answers[node] = [user, reply]
            extra.append(
                dict(
                    node_id=node,
                    timestamp=ts,
                    occurred_at=ts,
                    carrier="dialogue",
                    role="scoped_branch",
                    coop_mode="专项偏好",
                    app=app,
                    business_id=tpl["business_id"],
                    sub_service=service,
                    scope=scope,
                    kpi=tpl["参数"],
                    venue="",
                    dialogue_spec=dict(turn_count=2),
                    module_id="SCOPED_BRANCH",
                    input_modality="natural_language",
                    memory_events=ops,
                    structured_label=dict(should_write_memory=not recall),
                    branch=dict(
                        line=line,
                        title=title,
                        refs=refs,
                        banned=banned,
                        templates=[tpl] if recall else [],
                    ),
                )
            )
    hist.extend(extra)
    hist.sort(key=lambda x: x["timestamp"])
    index = {e["node_id"]: i for i, e in enumerate(hist)}
    for snap in s["multi_point_snapshots"]:
        snap["node_index"] = index[snap["node_id"]]
        snap["gold_memory_state"]["scoped_preferences"] = state(hist[: snap["node_index"] + 1])
    s["final_gold_memory_state"]["scoped_preferences"] = state(hist)
    card["actual_stage_a_events"] = len(hist)
    card["added_branch_dialogues"] = len(extra)


def state(events):
    return {op["key"]: op["kpi"] for e in events if "branch" in e for op in e["memory_events"]}


def history_line(event):
    """专项目标各自成线，原任务的临时替换、咨询和干扰跟随所属情节。"""
    if event.get("branch"):
        return event["branch"]["line"]
    return "主线"


def request_line(case, raw):
    """只将任务明确标注的域外和纯闲聊收口归入域外。"""
    if case.get("subtype_id") in {"I3_NEG_OOD_REFUSAL", "I3_NEG_CHITCHAT_CLOSE"} or (
        case.get("primitive") == "i3_ood_chitchat_and_midturn_switch"
        and not case.get("gold_intent_template")
    ):
        return "域外"
    sources = {history_line(raw[k]) for k in case["gold_evidence_node_ids"]}
    if len(sources) == 1:
        return next(iter(sources))
    return "主线"
