"""动态样本发布前核对。规划来自业务线定义和渲染前的事件安排，不从成品反推期望值。"""

from collections import Counter
from datetime import datetime, timedelta

from src.assessment_plan import profile_trial as pt


def _facts(event):
    # 只固定评测语义，不限制自然语言措辞和运行时的替代追问。
    facts = event.model_dump(
        mode="json",
        include={
            "子线",
            "发生时刻",
            "可见时刻",
            "类型",
            "输入形态",
            "单据",
            "参考动作",
            "参考轮次",
            "禁用证据",
            "预期记忆变化",
            "临时有效期至",
            "跨线依据",
            "参数记忆绑定",
            "子线规划路径",
        },
    )
    if event.单据 and isinstance(event.内容, dict):
        facts["单据字段"] = {
            k: event.内容.get(k)
            for k in (
                "app_id",
                "sub_service",
                "params",
                "start_time",
                "end_time",
                "uploaded_at",
                "execution_result",
                "selection_source",
                "duration_min",
            )
        }
    if not event.单据 and isinstance(event.内容, dict):
        facts["表单字段"] = event.model_dump(mode="json", include={"内容"})["内容"]
    return facts


def freeze_plan(plan, skeleton):
    lines = {}
    for i, spec in enumerate(plan.lines):
        name = "主线" if not i else ("支线" if len(plan.lines) == 2 else f"支线{i}")
        lines[name] = dict(
            应用=spec.app,
            用途=spec.service,
            次数=spec.count,
            周期=spec.cadence,
            门槛=pt.threshold(plan, spec),
            来源=spec.source,
            载体=spec.carrier,
            时段=spec.hour,
            关系=spec.relation,
            画质=spec.resolution,
            时延=spec.latency,
        )
    return dict(
        故事线=skeleton.故事线编号,
        活跃档位=plan.tier,
        周期门槛=plan.cycle_min,
        线路=lines,
        路径=sorted(skeleton.规划路径),
        当前会话路径=sorted(skeleton.规划路径),
        事件={e.编号: _facts(e) for e in skeleton.事件},
    )


def check_story(story, plan, *, published=False):
    issues, overview = [], []
    if not plan or not {"故事线", "路径", "线路", "事件", "当前会话路径"} <= plan.keys():
        return ["缺少渲染前的因子规划，无法校验"], []

    def check(label, expected, actual):
        if isinstance(expected, dict) and isinstance(actual, dict):
            for key in sorted(expected.keys() | actual.keys()):
                check(
                    f"{label} / {key}", expected.get(key, "缺少字段"), actual.get(key, "缺少字段")
                )
            return
        if isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
            for i, (x, y) in enumerate(zip(expected, actual), 1):
                check(f"{label} 第{i}项", x, y)
            return
        if expected != actual:
            issues.append(f"{label}，规划为 {expected}，实际为 {actual}")

    check("故事线", plan["故事线"], story.故事线编号)
    expected = set(plan["路径"])
    paths = set(story.规划路径)
    for path in sorted(expected ^ paths):
        issues.append(("缺少路径 " if path in expected else "多出路径 ") + path)
    events = sorted(story.事件, key=lambda e: datetime.fromisoformat(e.发生时刻))

    def input_mode(e):
        return "半结构化表单" if e.输入形态 == "半结构化" else e.输入形态

    check(
        "历史会话输入形式",
        sorted({p.split(" / ")[-1] for p in paths if " / 历史输入形态 / " in p}),
        sorted({input_mode(e) for e in events if e.类型 == "历史会话" and e.输入形态 != "结构化"}),
    )
    check("主支线", sorted(plan["线路"]), sorted({e.子线 for e in events}))
    check("事件编号", sorted(plan["事件"]), sorted(e.编号 for e in events))
    for e in events:
        if e.编号 not in plan["事件"]:
            continue
        actual = _facts(e)
        for key, value in plan["事件"][e.编号].items():
            check(f"{e.编号} {key}", value, actual.get(key))
        if e.单据:
            continue
        if published or e.参考对话:
            check(
                f"{e.编号} 对话轮次与角色",
                [(i, role) for i in range(1, e.参考轮次 + 1) for role in ("User", "Agent")],
                [(t.轮次, t.角色) for t in e.参考对话],
            )
            if e.参考对话 and e.输入形态 == "自然语言":
                check(f"{e.编号} 首轮用户输入", e.内容, e.参考对话[0].内容)
            check(
                f"{e.编号} 逐轮动作",
                [a.动作 for a in e.参考动作],
                [t.参考动作 for t in e.参考对话 if t.角色 == "Agent"],
            )
        if e.类型 == "当前会话":
            length = {1: "单轮", 2: "双轮", 3: "三轮及以上"}.get(e.参考轮次)
            if not any(p.endswith(f"会话长度 / {length}") for p in plan["当前会话路径"]):
                issues.append(f"{e.编号} 会话长度与因子路径不符")
            if e.输入形态 != "结构化" and not any(
                p.endswith(" / 输入形态 / " + input_mode(e)) for p in plan["当前会话路径"]
            ):
                issues.append(f"{e.编号} 输入形式与当前会话规划不符")
            refs = {k for a in e.参考动作 for k in a.引用证据}
            if refs:
                kinds = {
                    "语义" if x.预期记忆变化.应写入 else "情景" for x in events if x.编号 in refs
                }
                kind = "情景与语义" if len(kinds) > 1 else "仅" + next(iter(kinds), "未知") + "记忆"
                if not any(p.endswith("记忆类型组合 / " + kind) for p in plan["当前会话路径"]):
                    issues.append(f"{e.编号} 引用记录对应的记忆类型为{kind}，与规划不符")
            if bool(refs) != any("记忆需求形态 / 需要记忆 / " in p for p in plan["当前会话路径"]):
                issues.append(f"{e.编号} 当前会话的历史引用与记忆需求不符")

    for name, spec in plan["线路"].items():
        group = [e for e in events if e.子线 == name]
        receipts = [e for e in group if e.单据]
        chats = [e for e in group if e.类型 == "历史会话"]
        valid = [
            e
            for e in receipts
            if e.单据.执行结果 == "成功"
            and e.单据.选择来源 == spec["来源"]
            and e.单据.用途 == spec["用途"]
            and isinstance(e.内容, dict)
            and e.内容.get("app_id") == spec["应用"]
            and all(
                v is None or e.单据.参数.get(k) == v
                for k, v in [("resolution", spec["画质"]), ("rtt_ms", spec["时延"])]
            )
        ]
        # 重复次数只核对最初规划的同配置证据组，后续复用、干扰、改口不重复计入。
        n = spec["次数"]
        if n:
            carrier = "对话与单据" if receipts and chats else "仅对话" if chats else "仅单据"
            check(name + " 历史记录类型", spec["载体"], carrier)
        evidence = valid[:n]
        check(name + " 有效记录数", n, len(evidence))
        times = [datetime.fromisoformat(e.发生时刻) for e in evidence]
        if times:
            check(name + " 首次使用小时", spec["时段"], times[0].hour)
            if any(e.单据.参数 != evidence[0].单据.参数 for e in evidence):
                issues.append(name + " 重复记录的保障配置不一致")
        if spec["周期"] == "周":
            for a, b in zip(times, times[1:]):
                check(name + " 每周同一时刻", a + timedelta(days=7), b)
        if name != "主线":
            check(name + " 跨线引用", spec["关系"] == "相互支持", any(e.跨线依据 for e in group))
        writes = [e for e in valid if e.预期记忆变化.应写入]
        count = valid.index(writes[0]) + 1 if writes else 0
        if n >= spec["门槛"] and count < spec["门槛"]:
            issues.append(f"{name} 形成偏好至少需要 {spec['门槛']} 条记录，实际写入时有 {count} 条")
        overview.append(
            dict(
                线路=name,
                应用=pt.APPS[spec["应用"]]["cn"],
                单据=len(receipts),
                历史会话=len(chats),
                当前会话=sum(e.类型 == "当前会话" for e in group),
                规律=(
                    "每周" + "一二三四五六日"[times[0].weekday()] + times[0].strftime(" %H:%M")
                    if times and spec["周期"] == "周"
                    else "无固定周期"
                    if receipts
                    else "首次使用"
                ),
                门槛=spec["门槛"] if writes else None,
                形成次数=count,
                依据=[e.编号 for e in valid[:count]],
                失败=sum(e.单据.执行结果 != "成功" for e in receipts),
                交互=dict(Counter(f"{e.输入形态} · {e.参考轮次}轮" for e in group if not e.单据)),
            )
        )
    return issues, overview
