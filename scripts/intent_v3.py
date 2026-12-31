"""Routing release: plan -> Bailian surface -> spans and semantic graph -> independent audit."""

import json, re
from concurrent.futures import ThreadPoolExecutor, as_completed
from scripts.routing_physics import engine, SCENES, DOMAIN, check
from scripts.routing_entities import NEGATIVES
from scripts.routing_direction import bind
from scripts.routing_increment import validate_tokens
from scripts.semantic_training import SPEC, TREE, OUT, ROOT, load_config
from src.pipeline.llm_client import DashScopeClient

WORK = ROOT / ".cache/intent-training/semantic-v3-pilot"
RULES = engine()
CFG = load_config()["llm"]
SCENES_CN = {
    "开直播": "直播",
    "视频会议": "视频会议",
    "视频通话": "音视频通话",
    "看点播": "视频点播",
    "手游": "手机游戏",
    "传文件": "文件传输",
}
CLOUD = "算网助端(toC)"
POWER = "端网意图节能"
REL = {
    "BEFORE": "先后",
    "SIMULTANEOUS": "同时开始",
    "DURING": "期间执行",
    "OVERLAP": "部分重叠",
    "SHARE": "共享",
    "INHERIT": "继承",
    "DEPENDS_ON": "依赖",
    "MUTEX": "互斥备选",
    "PRIORITY_OVER": "优先",
    "INDEPENDENT": "独立",
}
SIGN = {
    "BEFORE": "先",
    "SIMULTANEOUS": "同时开始",
    "DURING": "期间",
    "OVERLAP": "重叠",
    "SHARE": "都",
    "INHERIT": "沿用",
    "DEPENDS_ON": "成功后才",
    "MUTEX": "二选一",
    "PRIORITY_OVER": "优先",
    "INDEPENDENT": "互不影响",
}
SYSTEM = """你是中文电信用户语料撰写者。返回JSON {"text":"用户本轮原话"}。仅写一条自然、简洁、真实的用户请求。输入是语义计划，不是原句。逐字使用每项给定词组，各一次，尤其不要替换业务名、参数、触发条件、意图关系词。参数短语整体照写。可自由调整语序、加入必要的口语连接词和标点，不额外添加未给出的时间、业务、设备、数值、网络动作、方向、限制、条件或承诺。不写解释、编号、括号、标签。两项请求各说清业务归属；按给定意图次序。不要把先后理解成依赖。历史只用来理解，当前只说本轮变更。不写先说业务、共同要求等指导语。若有表单，应用名填应用，活动填业务，保障填操作。"""


def load(p):
    return json.loads(p.read_text("utf8"))


def save(p, v):
    p.parent.mkdir(parents=True, exist_ok=True)
    temp = p.with_suffix(".tmp")
    temp.write_text(json.dumps(v, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    temp.replace(p)


def field(kind, value, **kw):
    return dict(kind=kind, value=value, **kw)


def metric(k, v, op):
    unit = "毫秒" if k == "时延" else "兆" if k == "上行速率" else ""
    return field(k, k + op + str(v) + unit, key=k, op=op, num=str(v), unit=unit)


def net(service, app, action="保障", d="", param=None):
    scene = SCENES_CN[service]
    f = ([field("应用", app)] if app else []) + [field("业务", service), field("操作", action)]
    if d:
        f.append(field("传输方向", d))
    if param:
        f.append(param)
    return dict(scene=scene, domain=DOMAIN, fields=f, label="新建")


def physical(intent):
    if intent["domain"] != DOMAIN:
        return
    f = intent["fields"]
    app = next((s["value"] for s in f if s["kind"] == "应用"), None)
    scene = intent["scene"]
    if intent.get("prior"):
        app = intent["prior"]["应用"]
    params = []
    for s in f:
        if s["kind"] in ("上行速率", "时延"):
            params.append(
                (s["kind"], OPS[s["op"]], int(s["num"]), "ms" if s["kind"] == "时延" else "Mbps")
            )
        if s["kind"] == "分辨率":
            if int(s["num"][:-1]) not in RULES.businesses[SCENES[scene][1]]["resolutions"]:
                raise ValueError(s)
    check(RULES, scene, app, params)


OPS = {
    "低于": "<",
    "高于": ">",
    "不超过": "<=",
    "不低于": ">=",
    "用": "=",
    "改成": "=",
    "不要": "!=",
}


def cohort(count=50, seed=1291, history=()):
    from scripts.routing_v3_planner import generate

    yield from generate(count, seed, history)


def pilot_plans():
    return load(ROOT / "tests/fixtures/routing_v3_plans.json")


POLITE = re.compile(r"麻烦|(?<![申邀聘恳敬])请(?!求|假|款|示)")
REFERENCE = re.compile(r"沿用(?:了)?(?:前面这个要求|这个时延|前一项的时延|上一个要求|前面的时延)")
INCOMPATIBLE = {
    "INDEPENDENT": ["DEPENDS_ON"],
    "DEPENDS_ON": ["INDEPENDENT"],
    "SIMULTANEOUS": ["BEFORE"],
    "BEFORE": ["SIMULTANEOUS"],
    "MUTEX": ["SIMULTANEOUS"],
}


def prompt(p):
    if not p["group"]:
        item = NEGATIVES[p["negative_id"]]
        return dict(
            仅限域外诉求=p.get("require") or item["hint"],
            必须出现=item["anchors"],
            措辞="用自己的话转述",
        )
    job = dict(
        表达=p["style"],
        需求=[[s["value"] for s in g["fields"]] for g in p["group"]],
        共同要求只说一次=[s["value"] for s in p["shared"]],
    )
    if p["style"].startswith("半结构化表单"):
        job["格式"] = "分号分隔的简短中文字段表单，使用适用字段名，勿用JSON。"
    if p["group"][0].get("prior"):
        job["说明"] = "只修改指代的已有会议，不说明旧配置，取消时延限制不取消会议。"
    if p["relation"]:
        job.update(
            关系=REL[p["relation"]],
            必须使用=SIGN[p["relation"]],
            说明="第一项先于第二项。"
            if p["relation"] == "BEFORE"
            else {
                "DURING": "第一项在第二项期间执行。",
                "DEPENDS_ON": "第一项成功才进行第二项。",
                "SHARE": "时延同时约束两个业务。",
                "INHERIT": "第二项明确沿用第一项的时延。",
                "PRIORITY_OVER": "第一项优先于第二项。",
            }.get(p["relation"], ""),
        )
    if any(g["domain"] == POWER for g in p["group"]):
        job["业务限制"] = (
            "端网协同省电由终端与网络侧共同完成。用户明确要求网络侧配合节能，保留指定的来电或消息。"
        )
    if p["relation"] == "MUTEX":
        job["说明"] = (
            "先完整说完两个方案，再说两个方案二选一。每个方案里的速率上下限都必须同时满足。"
        )
    if p["relation"] == "OVERLAP":
        job["说明"] = "具体说两项业务的使用时段有一部分重叠。"
    if p["relation"] == "DURING":
        job["说明"] = "先描述第二项，在第二项期间进行第一项。此处允许调换两组顺序。"
    if p["relation"] == "INHERIT":
        job["说明"] = "第二项必须写沿用前一项的时延。"
    if any(
        any(f["kind"] == "传输方向" and f["value"] == "上行" for f in g["fields"])
        and any(f["kind"] == "上行速率" for f in g["fields"])
        for g in p["group"]
    ):
        job["方向表达"] = "请把传输方向单独写成“上行”，例如“上行加速”，随后再写完整的上行速率短语。"
    if p.get("time_phrase"):
        job["时间表达"] = p["time_phrase"]
    if p["style"] == "礼貌请求":
        job["语气要求"] = "以请或麻烦开头"
    if p.get("generic"):
        job["约束"] = (
            "各组分别表达，保持字段相邻，不得把第一组的要求移给第二组。半结构化表单的字段名不重复给定词组。"
        )
    if p.get("require"):
        job["业务限制"] = p["require"]
    return job


def check_form_fields(text, spans):
    """检查用户表单明示的字段名，不把设备、触发条件或业务名当成应用。"""
    roles = {
        "应用": {"应用"},
        "应用名": {"应用"},
        "设备": {"终端"},
        "终端": {"终端"},
        "业务": {"业务", "算力", "对象", "关键业务", "保留业务", "操作"},
        "操作": {"操作"},
        "方向": {"传输方向"},
        "触发条件": {"触发电量", "触发条件"},
    }
    for m in re.finditer(
        r"(应用名?|设备|终端|业务|操作|方向|触发条件)\s*[：:=＝]\s*([^，,；;。\n]+)", text
    ):
        if any(s["start"] <= m.start() < s["end"] for s in spans):
            continue
        key = m[1]
        kinds = [s["kind"] for s in spans if m.start(2) <= s["start"] < m.end(2)]
        if not roles[key].intersection(kinds) or (
            key == "业务" and m[2].strip() in {"保障", "加速"}
        ):
            raise ValueError(
                f"表单字段与取值不符：{key}。按实际类型写字段，无应用名时省略应用，手机和平板写设备，息屏后写触发条件，也可用需求字段描述整项。"
            )


def aligned(p, text):
    found = []
    for j, g in enumerate(p["group"] + [dict(fields=p["shared"])], 1):
        owners = [j] if j <= len(p["group"]) else list(range(1, j))
        for f in g["fields"]:
            v = f["value"]
            matches = list(
                re.finditer(re.escape(v) + ("(?!速率)" if f["kind"] == "传输方向" else ""), text)
            )
            if len(matches) != 1:
                raise ValueError(v)
            start = matches[0].start()
            found.append(dict(f, start=start, end=start + len(v), owners=owners))
    # 只有归属唯一且有明确协同措辞时，才绑定网络侧。
    power = [j for j, g in enumerate(p["group"], 1) if g["domain"] == POWER]
    if len(power) == 1:
        for m in re.finditer("网络侧(?=配合)", text):
            if all(f["end"] <= m.start() or f["start"] >= m.end() for f in found):
                found.append(
                    dict(kind="对象", value=m.group(), start=m.start(), end=m.end(), owners=power)
                )
    found.sort(key=lambda s: s["start"])
    if any(a["end"] > b["start"] for a, b in zip(found, found[1:])):
        raise ValueError("重叠")
    if p["relation"] == "INHERIT":
        matches = list(REFERENCE.finditer(text))
        if len(matches) != 1:
            raise ValueError("缺少明确的句内时延指代")
        m = matches[0]
        start = m.start() + 2
        found.append(
            dict(kind="指代", value=text[start : m.end()], start=start, end=m.end(), owners=[2])
        )
        found.sort(key=lambda f: f["start"])
        if any(a["end"] > b["start"] for a, b in zip(found, found[1:])):
            raise ValueError("指代重叠")
    if p.get("generic"):
        if p["group"] and re.search("[：:=＝]", text):
            check_form_fields(text, found)
        if re.search(
            "网侧计算和本地接管|逐字保留|给定的要求|字段相邻|第一组|第二组|半结构化表单", text
        ):
            raise ValueError("出现写作指令")
        for g in p["group"]:
            bounds = [f["value"] for f in g["fields"] if f["kind"] == "上行速率"]
            if len(bounds) == 2:
                a, b = sorted(text.index(w) for w in bounds)
                if re.search("或|二选一", text[a:b]):
                    raise ValueError("速率上下界须同时满足")
    if p.get("generic") and p["style"] == "礼貌请求" and not POLITE.search(text):
        raise ValueError("缺少礼貌用语")
    if p["relation"] and SIGN[p["relation"]] not in text:
        raise ValueError("关系")
    if p["style"].startswith("半结构化表单") and "：" not in text:
        raise ValueError("表单")
    if not p["group"] and not all(w in text for w in prompt(p)["必须出现"]):
        raise ValueError("域外")
    return found


def render(p, feedback=None):
    path = WORK / f"{p['number']:02}.json"
    job = prompt(p)
    if feedback:
        job["上轮未通过原因"] = feedback
    if path.exists() and not feedback:
        old = load(path)
        if old["plan"] == p:
            try:
                project(p, old["text"])
            except ValueError as e:
                job["修正提示"] = str(e)
            else:
                return
    client = DashScopeClient(dict(CFG, max_retries=2), WORK)
    for attempt in range(6):
        res = client.call_json_sync(
            model=CFG["generator_model"],
            system=SYSTEM,
            user=json.dumps(job, ensure_ascii=False),
            max_tokens=360,
            tag=f"v3:{p['number']}",
            bypass_cache=True,
        )
        text = res.get("text", "")
        try:
            project(p, text)
        except ValueError as e:
            job["修正提示"] = "未逐字保留一次或发生重复，请重新表达：" + str(e)
            continue
        save(path, dict(plan=p, text=text, usage=client.usage, model=CFG["generator_model"]))
        return
    raise ValueError((p["number"], job["修正提示"]))


def parallel(fn, plans):
    with ThreadPoolExecutor(5) as ex:
        tasks = {ex.submit(fn, p): p["number"] for p in plans}
        for task in as_completed(tasks):
            try:
                task.result()
            except Exception as exc:
                raise RuntimeError(f"处理失败 {tasks[task]}") from exc


def audit(p):
    n = p["number"]
    path = WORK / f"{n:02}.json"
    record = load(path)
    if record["plan"] != p:
        raise ValueError("计划变化")
    job = dict(计划=prompt(p), 原文=record["text"])
    target = WORK / f"audit-{n:02}.json"
    if (
        target.exists()
        and load(target)["input"] == job
        and load(target)["result"].get("pass") is True
    ):
        return
    client = DashScopeClient(dict(CFG, max_retries=2), WORK)
    res = client.call_json_sync(
        model=CFG["judge_model"],
        system="""独立审查中文训练语料。计划的需求数组分组对应意图，原文允许换序和合理省略连接词。核查所有参数及归属、实体、操作、意图间关系方向、时间和触发条件，识别写作指导泄漏、错误表单字段、业务矛盾和明显病句。自然的省略、简短祈使、口语和表单可接受。跨场景业务限制只核对题中涉及的业务。只返回JSON {"pass":true或false,"reason":"具体简短原因"}。""",
        user=json.dumps(job, ensure_ascii=False),
        max_tokens=320,
        temperature=0.05,
        bypass_cache=True,
    )
    save(target, dict(input=job, result=res, model=CFG["judge_model"], usage=client.usage))
    if res.get("pass") is not True:
        print(n, res, flush=True)


CODES = {k: v["code"] for k, v in load(ROOT / "configs/semantic_slots.json").items()}
CODES.update(业务="SERVICE", 指代="REFERENCE", 指标="METRIC")
TIME = {"日期": "DATE", "开始时间": "START_TIME", "结束时间": "END_TIME", "持续时长": "DURATION"}
NORMAL = {
    "上午八点半": "08:30",
    "早上九点": "09:00",
    "晚上八点": "20:00",
    "下午三点": "15:00",
    "下午四点": "16:00",
    "一小时": "60分钟",
    "半小时": "30分钟",
    "明天": "+1天",
    "后天": "+2天",
}


def add_edge(edges, source, kind, target):
    if source and target:
        edges.append(dict(source=source, type=kind, target=target))


def project(p, text):
    n = p["number"]
    group = p["group"]
    fields = aligned(p, text)
    if p.get("generic") and p["relation"]:
        order = [s["owners"][0] for s in fields if len(s["owners"]) == 1]
        if order != sorted(order, reverse=p["relation"] == "DURING"):
            raise ValueError("业务顺序或归属冲突")
    slots = []
    entities = []
    tokens = []
    edges = []
    links = []
    paths = set()
    cursor = 0

    def token(word, code, role, owners, sid, mask=True):
        nonlocal cursor
        assert text[cursor : cursor + len(word)] == word
        tokens.append(
            dict(
                word=word,
                bio=code,
                value_bio=code,
                role_bio=role,
                mask=mask,
                role_mask=mask,
                role_bio_by_intent={str(x): role for x in owners},
                owners=owners,
                slot_id=sid,
                start=cursor,
                end=cursor + len(word),
            )
        )
        cursor += len(word)

    def gap(end):
        # Unassigned lexical items remain unscored until reviewed, never forced negatives.
        for w in re.findall(
            r"请问|请帮我|麻烦|帮我|同时开始|互不影响|二选一|沿用|优先|然后|另外|接着|期间|重叠|成功后才|不超过|小于|网络侧|网侧|时延|省电|。|.",
            text[cursor:end],
        ):
            token(
                w,
                "O",
                "O",
                [],
                None,
                not bool(re.search(r"[一-龥a-zA-Z0-9]", w))
                or w
                in (
                    "请问",
                    "请帮我",
                    "麻烦",
                    "帮我",
                    "的",
                    "我",
                    "请",
                    "给",
                    "把",
                    "用",
                    "在",
                    "为",
                    "要",
                    "了",
                    "吗",
                    "和",
                    "再",
                    "一下",
                    "想",
                    "从",
                    "到",
                    "也",
                    "让",
                    "并",
                    "然后",
                    "接着",
                    "另外",
                ),
            )

    for sid, f in enumerate(fields, 1):
        k, v = f["kind"], f["value"]
        raw_value = v
        prefixes = {
            "字幕首字时延": r"首字时延：?不超过",
            "接管时间": r"[用耗]时小于",
            "首包响应": "首包响应不超过",
            "额外延迟": "额外延迟不超过",
            "摘要篇幅": r"(?:篇幅：)?约",
        }
        if k in prefixes and not f.get("whole"):
            match = re.search(prefixes[k] + "$", text[: f["start"]])
            if not match:
                raise ValueError(("非保障参数缺少原文依据", k))
            f = dict(f, start=match.start())
            v = text[f["start"] : f["end"]]
        gap(f["start"])
        own = f["owners"]
        excluded = f.get("op") == "不要"
        category = (
            "时间"
            if k in TIME
            else "体验参数"
            if "num" in f
            or k in ("指标", "字幕首字时延", "接管时间", "首包响应", "额外延迟", "摘要篇幅")
            else "业务与应用"
        )
        norm = f.get("canonical", NORMAL.get(raw_value, raw_value))
        unit = f.get("norm_unit", {"毫秒": "ms", "兆": "Mbps"}.get(f.get("unit"), ""))
        canon = f.get("num", norm)
        if str(canon).isdigit():
            canon = int(canon)
        comparison = OPS.get(f.get("op"), "=")
        if k in ("字幕首字时延", "首包响应", "额外延迟", "接管时间", "摘要篇幅"):
            comparison = {"接管时间": "<", "摘要篇幅": "~="}.get(k, "<=")
        if k == "持续时长" and group[0].get("change") in ("INCREASE", "DECREASE"):
            comparison = "+" if group[0]["change"] == "INCREASE" else "-"
        comparison = f.get("comparison", comparison)
        slots.append(
            dict(
                id=sid,
                type=k,
                value=v,
                canonical=canon,
                operator=comparison,
                unit=unit,
                normalized=str(canon) + unit,
                role="排除"
                if excluded
                else "变化量"
                if comparison in ("+", "-")
                else f.get("role", "指定"),
                owners=own,
                group=category,
                start=f["start"],
                end=f["end"],
            )
        )
        components = [(v, CODES[k], "VALUE")]
        if "num" in f:
            components = [
                (k, "METRIC", "KEY"),
                (
                    f["op"],
                    "NEGATION"
                    if excluded
                    else "ACTION"
                    if f["op"] in ("用", "改成")
                    else "COMPARATOR",
                    "OPERATOR",
                ),
                (f["num"], "RESOLUTION" if k == "分辨率" else "QUANTITY", "VALUE"),
                (f["unit"], "UNIT", "UNIT"),
            ]
        atoms = {}
        for a, (word, kind, role) in enumerate(components):
            if not word:
                continue
            eid = len(entities) + 1
            atoms[role] = eid
            entities.append(
                dict(
                    id=eid,
                    text=word,
                    start=cursor,
                    end=cursor + len(word),
                    type=kind,
                    role=role,
                    slot_id=sid,
                    owners=own,
                    status="EXCLUDED" if excluded and role != "KEY" else "ACTIVE",
                )
            )
            token(word, ("I-" if a else "B-") + CODES[k], "B-" + role, own, sid)
        if "KEY" in atoms:
            add_edge(edges, atoms["VALUE"], "value_of", atoms["KEY"])
            add_edge(
                edges, atoms["OPERATOR"], "negates" if excluded else "operator_of", atoms["VALUE"]
            )
            add_edge(edges, atoms.get("UNIT"), "unit_of", atoms["VALUE"])
    gap(len(text))
    intents = []
    groups = []
    targets = []
    routes = []
    understanding = []
    for j, g in enumerate(group, 1):
        own = [s for s in slots if j in s["owners"]]
        by = {s["type"]: s for s in own}

        def atom(slot):
            if slot:
                return next(
                    e["id"] for e in entities if e["slot_id"] == slot["id"] and e["role"] == "VALUE"
                )

        def first(*keys):
            return next((by[k] for k in keys if k in by), None)

        obj = first("业务", "指代", "算力", "终端")
        action = first("操作")
        add_edge(edges, atom(first("业务")), "service_of", atom(first("应用")))
        add_edge(edges, atom(obj), "object_of", atom(action))
        add_edge(links, obj["id"], "作用于操作", action["id"])
        if "应用" in by:
            add_edge(links, obj["id"], "业务所属应用", by["应用"]["id"])
        for s in own:
            if s["role"] == "排除":
                edges.append(
                    dict(
                        source=atom(s),
                        target=atom(obj),
                        type="none",
                        mask=0,
                        excluded_relation="applies_to",
                        evidence="明确排除",
                    )
                )
            elif s["group"] != "业务与应用" or s["type"] in (
                "传输方向",
                "触发条件",
                "触发电量",
                "保留业务",
                "关键业务",
                "对象",
            ):
                add_edge(
                    edges, atom(s), "shared_by" if len(s["owners"]) > 1 else "applies_to", atom(obj)
                )
                add_edge(
                    links, s["id"], "共同生效" if len(s["owners"]) > 1 else "约束目标", obj["id"]
                )
            if s["role"] == "排除":
                add_edge(edges, atom(by[s["type"]]), "replaces", atom(s))
                add_edge(links, by[s["type"]]["id"], "新值替换旧值", s["id"])
        ids = [s["id"] for s in own]
        excluded = [s["id"] for s in own if s["role"] == "排除"]
        intent = dict(
            id=j,
            domain=g["domain"],
            scene=g["scene"],
            label=g["label"],
            status="请求办理",
            slots=ids,
            effective_slots=[i for i in ids if i not in excluded],
            excluded_slots=excluded,
            alternative_slots=[],
            evidence={s["type"]: s["value"] for s in own if s["group"] == "业务与应用"},
        )
        if p["relation"] == "INHERIT" and j == 2:
            (source,) = [
                s
                for s in slots
                if s["type"] == "时延" and s["owners"] == [1] and s["role"] == "指定"
            ]
            intent["inherited_slots"] = [source["id"]]
            add_edge(edges, atom(by["指代"]), "refers_to", atom(source))
            add_edge(links, by["指代"]["id"], "指代", source["id"])
        intents.append(intent)
        tid = "T" + str(j)
        gid = "G" + str(j)
        targets.append(
            dict(id=tid, members=[atom(s) for s in own if s == obj or s["type"] == "应用"])
        )
        groups.append(
            dict(
                id=gid,
                targets=[tid],
                members=[e["id"] for e in entities if j in e["owners"]],
                task="prior-1" if g.get("prior") else gid,
            )
        )
        routes.append(
            dict(
                group=gid,
                scene=g["domain"],
                history="唯一有效候选" if g.get("prior") else "无需历史",
                decision="复用历史场景" if g.get("prior") else "确认场景",
            )
        )
        if g["domain"] == DOMAIN:
            paths.add(
                "场景任务 / 业务与应用 / "
                + DOMAIN
                + " / 业务类型 / "
                + SPEC["保障业务因子"][g["scene"]]
            )
            paths.add(
                "意图表达 / 信息呈现 / 业务对象 / 是否提及应用 / "
                + ("是" if "应用" in by else "否")
            )
            if g.get("prior"):
                before = g["prior"]
                after = dict(before)
                op = g["change"]
                if op in ("INCREASE", "DECREASE"):
                    k = "持续时间"
                    delta = int(by["持续时长"]["canonical"].removesuffix("分钟"))
                    val = before[k] + (delta if op == "INCREASE" else -delta)
                elif op == "DELETE":
                    k, val = "时延", None
                elif op == "REPLACE":
                    k, val = "传输方向", by["传输方向"]["canonical"]
                else:
                    raise ValueError("未知历史操作")
                if val is None:
                    del after[k]
                else:
                    after[k] = val
                change = dict(
                    task="prior-1",
                    field=k,
                    operation=g["change"],
                    before=before[k],
                    after=val,
                    evidence=ids,
                )
                understanding.append(
                    dict(
                        group=gid,
                        template="tencentmeeting/meeting",
                        state_change=[change],
                        expected_state=after,
                        undo={k: before[k]},
                    )
                )
        else:
            paths.add("场景任务 / 业务与应用 / " + g["domain"])
    rel = p["relation"]
    relation = []
    human = []
    if rel:
        a, b = (2, 1) if rel in ("DEPENDS_ON", "INHERIT") else (1, 2)
        marker = SIGN[rel]
        pos = text.index(marker)
        relation = [
            dict(
                source="G" + str(a),
                target="G" + str(b),
                type=rel,
                start=pos,
                end=pos + len(marker),
                evidence=marker,
            )
        ]
        human = [dict(source=a, target=b, labels=[REL[rel]])]
    shape = (
        ["域外拒识", "单场景单意图", "单场景多意图"][len(group)]
        if len({g["domain"] for g in group}) <= 1
        else "多场景多意图"
    )
    form = "半结构化表单" if p["style"].startswith("半结构化") else "自然语言"
    paths.add("意图表达 / 信息呈现 / 输入形态 / " + form)
    paths.add(
        "意图表达 / 诉求主干 / 核心操作 / "
        + ("修改" if understanding else "新建" if group else "无业务操作")
    )
    if POLITE.search(text):
        paths.add("意图表达 / 句式修饰 / 标准用词与句法 / 使用礼貌用语")
    row = dict(
        id=f"v3-routing-{n:03}",
        text=text,
        input=dict(
            text=text,
            source="UE",
            form=form,
            previous=group[0].get("prior") if group else None,
            history_candidates=["prior-1"] if understanding else [],
        ),
        scope="RESUME" if understanding else "ID" if group else "OOD",
        count_mask=bool(group),
        intents=intents,
        domains=list(dict.fromkeys(i["domain"] for i in intents)) or ["域外"],
        intent_count=len(group),
        structure=shape,
        pattern=form
        if form == "半结构化表单"
        else "直接说明"
        if p["style"] == "礼貌请求" and not POLITE.search(text)
        else p["style"],
        intent_labels=list(dict.fromkeys(i["label"] for i in intents)) or ["拒识"],
        tokens=tokens,
        slots=slots,
        entities=entities,
        entity_complete=all(t["mask"] for t in tokens),
        slot_relations=links,
        entity_relations=edges,
        candidate_targets=targets,
        target_pairs=[dict(source="T1", target="T2", label="DIFFERENT_GROUP")] if rel else [],
        intent_groups=groups,
        slot_assignments=[
            dict(
                entity=e["id"],
                groups=["G" + str(j) for j in e["owners"]],
                status="EXCLUDED"
                if e["status"] == "EXCLUDED"
                else "SHARED"
                if len(e["owners"]) > 1
                else "SINGLE",
                mask=True,
            )
            for e in entities
        ],
        intent_relations=relation,
        relations=human,
        relation_masks={
            k: 1 if rel == k else 0 if k in INCOMPATIBLE.get(rel, []) else None for k in REL
        },
        unlisted_pair_mask=False,
        routing=routes or [dict(decision="域外拒识")],
        understanding=understanding,
        factor_paths=sorted(paths),
        render_source=CFG["generator_model"],
    )
    if not group:
        mid = p["negative_id"]
        row.update(negative_id=mid, negative_layer=NEGATIVES[mid]["layer"])
    if understanding:
        row["history_links"] = [
            dict(
                entity=next(e["id"] for e in entities if e["type"] == "REFERENCE"),
                task="prior-1",
                relation="refers_to",
            )
        ]
    bind(RULES, row)
    if set(row["factor_paths"]) - TREE:
        raise ValueError(set(row["factor_paths"]) - TREE)
    validate_tokens(row)
    return row


def record(p):
    n = p["number"]
    r = load(WORK / f"{n:02}.json")
    if r["plan"] != p:
        raise ValueError("计划变化")
    if r.get("source"):
        original = load(OUT / "batch_20261230_175908" / "network.json")
        if (
            r["source"] != original["batch_id"]
            or r["model"] != original["model"]
            or (f"v3-routing-{n:03}", r["text"])
            not in {(x["id"], x["text"]) for x in original["samples"]}
        ):
            raise ValueError("试点原文变化")
    elif r["model"] != CFG["generator_model"] or not r["usage"]["calls_by_model"].get(r["model"]):
        raise ValueError("缺少渲染记录")
    return project(p, r["text"])


def label_job(row):
    groups = []
    for i in row["intents"]:
        spans = []
        for sid in i["slots"]:
            slot = row["slots"][sid - 1]
            spans.append(
                dict(
                    原文=slot["value"],
                    类型=slot["type"],
                    运算=slot["operator"],
                    规范值=slot["normalized"],
                    角色=slot["role"],
                    共享=len(slot["owners"]) > 1,
                    分词=[
                        t["word"] + " / " + t["bio"] + " / " + t["role_bio"]
                        for t in row["tokens"]
                        if t["slot_id"] == sid
                    ],
                )
            )
        groups.append(
            dict(
                需求编号="G" + str(i["id"]),
                领域="网络保障" if i["domain"] == DOMAIN else i["domain"],
                业务=i["scene"],
                操作=i["label"],
                实体及参数=spans,
                继承=[row["slots"][sid - 1]["value"] for sid in i.get("inherited_slots", [])],
            )
        )
    return dict(
        用户原文=row["text"],
        前态=row["input"]["previous"],
        需求=groups,
        需求关系=row["intent_relations"],
        实体关系=row["entity_relations"],
        关系监督=row["relation_masks"],
        路由=row["routing"],
        变化=row["understanding"],
    )


def review_job(p):
    job = label_job(record(p))
    # Mixed requests must carry the annotation convention for each individual metric.
    for group in job["需求"]:
        if group["业务"] == "关键消息可达":
            group["业务定义"] = (
                "节能期间保持指定消息可达。额外延迟是节能策略允许的消息延迟上限。只有另有独立的网络保障请求时才拆分，按原文核对。"
            )
        for span in group["实体及参数"]:
            if span["类型"] in ("接管时间", "额外延迟", "首包响应", "字幕首字时延", "摘要篇幅"):
                span["适用规范"] = (
                    "算网助端或端网节能，仅整段B-VALUE，规范值含单位，运算符单列，无需拆词。"
                )
            elif (
                any(g["领域"] != "网络保障" for g in job["需求"])
                and span["类型"] in ("时延", "上行速率", "分辨率")
                and len(span["分词"]) > 1
            ):
                span["适用规范"] = (
                    "网络保障，外层为同一指标的B/I，成分层分别核查KEY、OPERATOR、VALUE、UNIT（如有）。"
                )
    return job


def review_prefix(job):
    return (
        "scoped"
        if any("适用规范" in s for g in job["需求"] for s in g["实体及参数"])
        else "checked"
    )


def label_review(p):
    n = p["number"]
    job = review_job(p)
    path = WORK / f"{review_prefix(job)}-{n:02}.json"
    if path.exists() and load(path)["input"] == job and load(path)["result"].get("pass") is True:
        return
    client = DashScopeClient(dict(CFG, max_retries=2), WORK)
    res = client.call_json_sync(
        model=CFG["judge_model"],
        system="""你是独立标注复核员，按原文与给定标注核对每项需求。核查业务和应用的实体边界、参数对应的需求、数值比较与单位、否定、方向、时序、继承与状态变化。不要按实体出现先后猜需求编号，按给定G编号。DURING从被包含者指向外层，INHERIT和DEPENDS_ON指向来源，SHARE只在原文提一次。分词记录为原文 / 外层BIO / 成分BIO。网络保障的整段指标是一个外层跨度，内部拆成KEY、OPERATOR、VALUE、UNIT，如“时延不超过40毫秒”分为时延/不超过/40/毫秒。应用用APP，开直播、视频会议、手游等为SERVICE，保障和加速为ACTION，单独方向为DIRECTION。端网节能与网侧算力场景用整段VALUE，保留单位，不拆比较符；网络协同和消息保留是同一节能目标。域外只判拒识。对照具体文字指出实质矛盾，无矛盾则通过。只返回JSON {"pass":布尔值,"reason":"简短依据"}。""",
        user=json.dumps(job, ensure_ascii=False),
        max_tokens=750,
        temperature=0.0,
        bypass_cache=True,
    )
    save(path, dict(input=job, result=res, model=CFG["judge_model"], usage=client.usage))
    if res.get("pass") is not True:
        print(n, res, flush=True)


SCHEMA = load(ROOT / "configs/routing_v3_labels.json")


def legacy_entities(row):
    for entity in row["entities"]:
        mapped = SCHEMA["实体映射"][entity["type"]]
        roles = SCHEMA["旧角色提示"]
        yield dict(
            entity_id=entity["id"],
            start=entity["start"],
            end=entity["end"],
            type=mapped,
            entity_mask=mapped is not None,
            role=roles.get(entity["status"], roles.get(entity["type"])),
        )


def validate_v3(data, plans=None):
    if (
        not data
        or len({r["id"] for r in data}) != len(data)
        or len({r["text"] for r in data}) != len(data)
    ):
        raise ValueError("批次为空或重复")
    if plans is None:
        plans = [r["plan"] for r in data] if all("plan" in r for r in data) else pilot_plans()
    for r, p in zip(data, plans, strict=True):
        for g in p["group"]:
            physical(g)
        validate_tokens(r)
        bind(RULES, r, validate=True)
        if project(p, r["text"]) != {k: v for k, v in r.items() if k != "plan"}:
            raise ValueError("与独立计划重投影不一致 " + r["id"])
        for e in r["entities"]:
            if e["type"] not in SCHEMA["实体映射"] or e["role"] not in SCHEMA["成分角色"]:
                raise ValueError("未登记的实体类型或成分角色")
            if r["text"][e["start"] : e["end"]] != e["text"]:
                raise ValueError("实体跨度错误")
        for link in r["entity_relations"]:
            a, b = [r["entities"][link[key] - 1] for key in ("source", "target")]
            if link["type"] == "refers_to":
                if a["type"] != "REFERENCE" or b["slot_id"] not in r["intents"][1].get(
                    "inherited_slots", []
                ):
                    raise ValueError("错误指代")
            elif not set(a["owners"]) & set(b["owners"]):
                raise ValueError("跨意图错绑")
            if link["type"] == "applies_to" and a["status"] != "ACTIVE":
                raise ValueError("非生效约束")

        for g in r["intents"]:
            owned = [e for e in r["entities"] if g["id"] in e["owners"]]
            if g["domain"] == DOMAIN and r["scope"] == "ID":
                for key in ["SERVICE", "ACTION"]:
                    if not any(e["type"] == key for e in owned):
                        raise ValueError("缺失业务或操作")
        for ch in r["understanding"]:
            state = dict(r["input"]["previous"])
            for op in ch["state_change"]:
                k = op["field"]
                if state[k] != op["before"]:
                    raise ValueError("历史状态错绑")
                if op["operation"] == "DELETE":
                    del state[k]
                else:
                    state[k] = op["after"]
            if state != ch["expected_state"]:
                raise ValueError("后态不符")
    from scripts.routing_physics import combinations_of

    return dict(
        total_intents=sum(r["intent_count"] for r in data),
        unique_combinations=len(set(combinations_of(data))),
        relation_types=len({e["type"] for r in data for e in r["intent_relations"]}),
        entity_count=sum(len(r["entities"]) for r in data),
        supervised_tokens=sum(t["mask"] for r in data for t in r["tokens"]),
        total_tokens=sum(len(r["tokens"]) for r in data),
    )


if __name__ == "__main__":
    from scripts.routing_v3_batch import main

    main()
