"""第三阶段离线规划。先选客观因子，逐画像召回，再展开事件和会话。"""

import json
import random
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8-sig"))


TREE = load("因子树/因子树.json")
CONFIG = load("configs/default.json")
APPS = CONFIG["business_rules"]["app_catalog"]
SEP = " / "
DIMS = ("业务偏好", "上网规律", "时空移动", "网络环境", "关键质量指标", "用户容忍度")
CATEGORIES = {
    "会议": "meeting",
    "视频": "vod_streaming",
    "开直播": "live_streaming",
    "游戏": "mobile_game",
    "看直播": "watch_live",
    "短视频": "short_video",
    "语音通话": "voip",
    "视频通话": "voip",
}
HOURS = {10: "白天", 14: "白天", 19: "晚间", 20: "晚间", 21: "晚间"}


def index(nodes):
    for n in nodes:
        yield n["路径"], n
        yield from index(n["子项"])


NODES = dict(index(TREE["维度"]))


def route(path, choices=None, rng=None):
    """独立子树完全展开。组合全选，分支未激活时拒绝额外指令。"""
    choices = choices or {}
    used = set()
    rng = rng or random.Random(0)

    def walk(n):
        p = n["路径"]
        children = {x["名称"]: x for x in n["子项"]}
        if not children:
            if n["类型"] not in ("叶子", "取值"):
                raise ValueError(p)
            return [p]
        if p in choices:
            used.add(p)
            names = choices[p]
            names = [names] if isinstance(names, str) else names
        elif n["类型"] == "组合":
            names = list(children)
        else:
            names = rng.sample(sorted(children), rng.randint(n["下限"], n["上限"]))
        if (
            not n["下限"] <= len(names) <= n["上限"]
            or len(set(names)) != len(names)
            or not set(names) <= children.keys()
        ):
            raise ValueError(p)
        return [leaf for k in sorted(names) for leaf in walk(children[k])]

    leaves = walk(NODES[path])
    if choices.keys() - used:
        raise ValueError("指令落入非激活分支")
    return leaves


def route_audit():
    """逐叶固定祖先分支，从所属维度重放，只验证树内可达性。"""
    rows = []
    for leaf, node in NODES.items():
        if node["子项"]:
            continue
        parts = leaf.split(SEP)
        choices = {}
        for depth, target in enumerate(parts[1:], 1):
            path = SEP.join(parts[:depth])
            parent = NODES[path]
            if parent["类型"] == "组合":
                continue
            others = [c["名称"] for c in parent["子项"] if c["名称"] != target]
            choices[path] = [target, *others[: max(0, parent["下限"] - 1)]]
        if leaf not in route(parts[0], choices):
            raise ValueError("不可达路径 " + leaf)
        rows.append(dict(维度=parts[0], 目标路径=leaf, 结构可达=True))
    return rows


@dataclass(frozen=True)
class Line:
    app: str
    service: str
    hour: int
    count: int
    carrier: str = "仅单据"
    resolution: int | None = None
    mobile: bool = False
    latency: int | None = None
    smooth: bool = False
    cadence: str = "无固定周期"
    source: str = "原因未知"
    memory: bool = False
    relation: str = "相互独立"


@dataclass(frozen=True)
class Plan:
    name: str
    lines: tuple[Line, ...]
    tier: str = "medium"
    cycle_min: int = 4
    anchor: str = "2026-12-14T08:00:00+08:00"


def threshold(plan, line):
    return (
        plan.cycle_min
        if line.cadence == "周"
        else CONFIG["memory"]["frequency_bands_by_activity"][plan.tier]["high_freq_fastpath"][0]
    )


def frequency(n, limit):
    return (
        "零次"
        if n == 0
        else "偶发未达门槛"
        if n < limit
        else "刚达门槛"
        if n == limit
        else "稳定高频"
    )


def business(line):
    app = APPS.get(line.app)
    if not app or line.service not in app["sub_services"]:
        raise ValueError("应用或用途不在白名单")
    services = CONFIG["business_rules"]["businesses"]
    cfg = next(
        (x for x in services.values() if x["cn"] == line.service), services[app["business_id"]]
    )
    if line.resolution is not None and line.resolution not in cfg["resolutions"]:
        raise ValueError("业务不支持该分辨率")
    if line.hour not in HOURS or line.count < 0 or line.cadence not in ("无固定周期", "周"):
        raise ValueError("试点时段或周期不支持")
    if line.carrier not in ("仅单据", "仅对话", "对话与单据"):
        raise ValueError("未知载体")
    if line.source not in ("用户自主选择", "系统默认", "被动调整", "原因未知"):
        raise ValueError("未知配置来源")
    if line.latency is not None and line.latency <= 0:
        raise ValueError("非法时延")
    prefix = "场景任务 / 业务与应用 / 意图生成体验保障 / "
    paths = route(prefix + "业务类型", {prefix + "业务类型": line.service})
    paths += route(prefix + "目标应用", {prefix + "目标应用": "指定应用"})
    use = "主用途" if line.service == app["sub_services"][0] else "其他已支持用途"
    paths += route(prefix + "子业务类型", {prefix + "子业务类型": use})
    for factor, value in [
        ("时间段数量", "单时间段"),
        ("时间跨度", "当日"),
        ("保障周期", "单次"),
        ("生效方式", "预约生效"),
    ]:
        key = "场景任务 / 时间 / " + factor
        paths += route(key, {key: value})
    if line.resolution or line.latency:
        key = "场景任务 / 任务/工具参数 / 已指定参数 / 参数约束形式"
        if line.resolution:
            paths += route(key, {key: "精确值"})
        if line.latency:
            paths += route(key, {key: "上限"})
    else:
        paths += route("场景任务 / 任务/工具参数 / 未指定参数")
    return dict(
        应用=app["cn"],
        用途=line.service,
        开始小时=line.hour,
        移动场景=line.mobile,
        要求流畅=line.smooth,
        分辨率=line.resolution,
        往返时延上限=line.latency,
        业务路径=paths,
    )


def objective(plan):
    if (
        not plan.lines
        or any(spec.count == 0 for spec in plan.lines[1:])
        or (not plan.lines[0].count and len(plan.lines) > 1)
    ):
        raise ValueError("支线需要已存在的主线和事件")
    if plan.cycle_min < 1 or plan.tier not in CONFIG["memory"]["frequency_bands_by_activity"]:
        raise ValueError("门槛方案无效")
    root = "故事线 / 时间轴 / 历史范围 / "
    lines = []
    for i, spec in enumerate(plan.lines):
        b = business(spec)
        lim = threshold(plan, spec)
        name = "主线" if not i else f"支线{i}"
        paths = []
        if spec.count:
            rel = "故事线 / 事件关系 / "
            key = rel + "有效重复次数"
            value = frequency(spec.count, lim)
            paths += route(key, {key: value, key + SEP + value + " / 重复关系": "同配置"})
            period = rel + "周期粒度"
            opts = {period: "无固定周期"}
            if spec.cadence == "周":
                base = period + " / 固定周期 / "
                opts = {
                    period: "固定周期",
                    base + "重复间隔": "周",
                    base + "周期内时间浮动": "无浮动",
                    base + "周期缺失": "无缺失",
                }
            paths += route(period, opts)
            paths += route("故事线 / 历史事件与证据 / 发生时段 / " + HOURS[spec.hour])
            if spec.carrier != "仅对话":
                paths += route("故事线 / 历史事件与证据 / 配置选择方式 / " + spec.source)
            if i:
                key = rel + "主线与支线关系 / 存在支线 / 支线作用"
                paths += route(key, {key: spec.relation})
            elif len(plan.lines) == 1:
                paths += route(rel + "主线与支线关系 / 仅主线")
        lines.append(
            dict(
                子线=name,
                任务=b,
                历史场次=spec.count,
                证据来源=spec.carrier if spec.count else None,
                周期=spec.cadence,
                选择来源=spec.source if spec.count and spec.carrier != "仅对话" else None,
                重复门槛=lim,
                子线路径=paths,
            )
        )
    return dict(历史范围=root + ("已有" if plan.lines[0].count else "空白"), 子线=lines)


def demand(obj):
    jobs = [spec["任务"] for spec in obj["子线"]]
    return dict(
        zip(
            DIMS,
            [
                [x["应用"] + "·" + x["用途"] for x in jobs],
                sorted({x["开始小时"] for x in jobs}),
                any(x["移动场景"] for x in jobs) or None,
                [x["往返时延上限"] for x in jobs if x["往返时延上限"]],
                [x["分辨率"] for x in jobs if x["分辨率"]],
                "卡顿暴露仅作背景" if any(x["要求流畅"] for x in jobs) else None,
            ],
            strict=True,
        )
    )


def observations(u):
    b = u["dim_b_app_behavior"]
    c = u["dim_c_spatio_temporal"]
    d = u["dim_d_network_exp"]
    return dict(
        应用=b["frequent_apps"],
        类别=b["app_usage_profile"],
        小时=c["active_hours"],
        小区数=c["mobility"]["n_cells"],
        时延=d["latency_profile"].get("median_ms"),
        分辨率=d["resolution_mode"].get("mode_value"),
        卡顿暴露=d["stall_proxy"].get("stall_ratio"),
    )


def match(plan, pool, usage=None):
    obj = objective(plan)
    need = demand(obj)
    usage = usage or {}
    ranked = []
    for i, u in enumerate(pool, 1):
        o = observations(u)
        apps = [
            2
            if o["应用"].get(spec.app, 0) > 0
            else 1
            if o["类别"].get(CATEGORIES.get(spec.service), 0) > 0
            else 0
            for spec in plan.lines
        ]
        if not apps[0]:
            continue
        support = dict(
            业务偏好=min(apps),
            上网规律=int(all(o["小时"].get(str(h), 0) > 0 for h in need["上网规律"])),
        )
        if need["时空移动"]:
            support["时空移动"] = int((o["小区数"] or 0) > 1)
        if need["网络环境"]:
            support["网络环境"] = int(
                o["时延"] is not None and 0 <= o["时延"] <= min(need["网络环境"])
            )
        if need["关键质量指标"]:
            support["关键质量指标"] = int(set(need["关键质量指标"]) == {o["分辨率"]})
        if need["用户容忍度"]:
            support["用户容忍度"] = "有暴露记录" if o["卡顿暴露"] is not None else "未观测"
        score = (
            min(apps),
            sum(apps),
            sum(v for k, v in support.items() if k not in ("业务偏好", "用户容忍度")),
        )
        full = (
            min(apps) == 2
            and all(v for v in support.values())
            and not need["用户容忍度"]
            and not need["时空移动"]
        )
        ranked.append(
            dict(
                序号=i,
                支持=support,
                排序=score,
                复用次数=usage.get(i, 0),
                方式="原始复用" if full else "派生补充",
            )
        )
    ranked.sort(key=lambda r: (*[-x for x in r["排序"]], r["复用次数"], r["序号"]))
    return dict(条件=need, 扫描=len(pool), 召回=len(ranked), 候选=ranked[:3])


def bind(plan, result, review=None):
    review = review or {}
    if result["条件"] != demand(objective(plan)):
        raise ValueError("画像需求错配")
    choices = result["候选"]
    if not choices and review.get("推荐", 0) != 0:
        raise ValueError("无可用候选")
    selected = None
    if choices:
        rank = review.get("推荐", 1)
        if type(rank) is not int or rank < 1 or rank > len(choices):
            raise ValueError("候选越界")
        if any(choices[rank - 1][k] != choices[0][k] for k in ("排序", "复用次数")):
            raise ValueError("不允许越过事实优先级")
        selected = choices[rank - 1]
    mode = selected["方式"] if selected else "全新合成"
    notes = review.get("说明", "")
    settings = [
        dict(
            应用=APPS[spec.app]["cn"],
            用途=spec.service,
            小时=spec.hour,
            周期=spec.cadence,
            移动要求=spec.mobile,
            分辨率像素高度=spec.resolution,
            往返时延上限毫秒=spec.latency,
            要求流畅=spec.smooth,
        )
        for spec in plan.lines
    ]
    return dict(
        情境假设=settings,
        方式=mode,
        原表序号=selected["序号"] if selected else None,
        来源="原始观测仅按序号引用，未观测的情境为规划设定"
        if selected
        else "纯合成，不计入原始分布",
        需求=result["条件"],
        支持=selected["支持"] if selected else {},
        语义复核=notes,
        模型草案=review.get("合成设定", ""),
        合成设定=settings if mode != "原始复用" else [],
    )


def sessions(mode, rounds, memory=False):
    if mode not in ("自然语言", "半结构化表单", "结构化") or rounds not in (1, 2, 3):
        raise ValueError("试点仅支持三种输入及一至三轮")
    turns = []
    for num in range(1, rounds + 1):
        act = (
            "提出需求 / 新建"
            if num == 1
            else "补充信息 / " + ("补齐全部缺项" if num == rounds else "仅补充部分信息")
        )
        p = "交互过程 / 单轮交互行为 / " + act
        paths = route(p)
        if mode != "结构化":
            paths += route("意图表达 / 信息呈现 / 输入形态 / " + mode)
        if num == 1:
            mem = "意图表达 / 信息呈现 / 记忆需求形态 / "
            paths += route(
                mem
                + (
                    "需要记忆 / 记忆需求数量 / 单条记忆（1条） / 记忆类型组合 / 仅语义记忆"
                    if memory
                    else "无需记忆"
                )
            )
        turns.append(dict(轮次=num, 输入形态=mode, 路径=paths))
    length = "交互过程 / 交互轮数 / 会话长度 / " + ("单轮", "双轮", "三轮及以上")[rounds - 1]
    return dict(轮数路径=route(length), 轮次=turns)


def event_paths(carrier, mode):
    key = "故事线 / 历史事件与证据 / 事件证据来源 / " + carrier
    paths = route(key + " / 场所识别线索 / 无")
    if carrier != "仅单据" and mode != "结构化":
        paths += route(key + " / 历史输入形态 / " + mode)
    if carrier == "对话与单据":
        paths += route("故事线 / 事件关系 / 跨源事件关联 / 同一场次 / 多源证据关系 / 信息互补")
    return paths


def audit_point(line, events, session):
    paths = [*line["子线路径"], *line["任务"]["业务路径"], *session["轮数路径"]]
    for turn in session["轮次"]:
        paths.extend(turn["路径"])
    autonomous = 0
    for e in events:
        paths.extend(e["载体路径"])
        autonomous += any(
            a.get("选择来源") == "用户自主选择" and a["类型"] == "预置单据" for a in e["证据"]
        )
    if not events:
        paths += route("故事线 / 时间轴 / 历史范围 / 空白")
    return dict(
        规划路径=sorted(set(paths)),
        独立场次=len(events),
        自主选择单据场次=autonomous,
        自主单据达到高频门槛=line["周期"] == "无固定周期" and autonomous >= line["重复门槛"],
    )


def materialize(plan, profile, mode="自然语言", rounds=1):
    obj = objective(plan)
    if profile["需求"] != demand(obj):
        raise ValueError("画像绑定与客观需求不符")
    anchor = datetime.fromisoformat(plan.anchor)
    events = []
    points = []
    if not anchor.tzinfo:
        raise ValueError("缺少时区")
    for i, (spec, line) in enumerate(zip(plan.lines, obj["子线"], strict=True)):
        name = line["子线"]
        refs = []
        for j in range(spec.count):
            offset = spec.count - j
            day = offset * 7 if spec.cadence == "周" else offset * (offset + 1) // 2
            at = anchor.replace(hour=spec.hour, minute=0) - timedelta(days=day)
            key = f"{name}·场次{j + 1}"
            evidence = []
            if spec.carrier != "仅单据":
                evidence.append(
                    dict(类型="会话", 可见时刻=at.isoformat(), 会话=sessions(mode, rounds))
                )
            if spec.carrier != "仅对话":
                evidence.append(
                    dict(
                        类型="预置单据",
                        可见时刻=(at + timedelta(hours=1)).isoformat(),
                        选择来源=spec.source,
                        来源说明="试验设定，不作真实执行证明",
                    )
                )
            refs.append(key)
            events.append(
                dict(
                    场次=key,
                    子线=name,
                    开始=at.isoformat(),
                    任务=deepcopy(line["任务"]),
                    载体路径=event_paths(spec.carrier, mode),
                    证据=evidence,
                )
            )
        session = sessions(mode, rounds, spec.memory)
        audit = audit_point(line, [e for e in events if e["子线"] == name], session)
        points.append(
            dict(
                评测点=name + "·当前",
                子线=name,
                请求时刻=anchor.isoformat(),
                任务=deepcopy(line["任务"]),
                引用场次=refs,
                会话=session,
                核查=audit,
            )
        )
    events.sort(key=lambda e: (e["开始"], e["场次"]))
    result = dict(
        故事线=plan.name, 客观规划=obj, 画像=deepcopy(profile), 事件=events, 评测点=points
    )
    validate(result)
    return result


def validate(record):
    lines = {x["子线"]: x for x in record["客观规划"]["子线"]}
    if len(lines) != len(record["客观规划"]["子线"]) or record["画像"]["需求"] != demand(
        record["客观规划"]
    ):
        raise ValueError("规划错配")
    events = {e["场次"]: e for e in record["事件"]}
    if len(events) != len(record["事件"]) or len(lines) != len(record["评测点"]):
        raise ValueError("实例重复")
    if set(lines) != {p["子线"] for p in record["评测点"]}:
        raise ValueError("子线缺失")
    for p in record["评测点"]:
        line = lines[p["子线"]]
        expected = [e["场次"] for e in events.values() if e["子线"] == p["子线"]]
        if p["引用场次"] != expected or len(expected) != line["历史场次"]:
            raise ValueError("场次串线或计数不符")
        if p["任务"] != line["任务"]:
            raise ValueError("任务错绑")
        if p["核查"] != audit_point(line, [events[k] for k in expected], p["会话"]):
            raise ValueError("评测点证据不符")
        prev = None
        for k in expected:
            e = events[k]
            if e["任务"] != p["任务"]:
                raise ValueError("业务与子线不一致")
            at = datetime.fromisoformat(e["开始"])
            if at.hour != p["任务"]["开始小时"] or (
                prev and (at <= prev or line["周期"] == "周" and at - prev != timedelta(days=7))
            ):
                raise ValueError("场次排布错误")
            prev = at
            kinds = [a["类型"] for a in e["证据"]]
            if (
                kinds
                != {"仅单据": ["预置单据"], "仅对话": ["会话"], "对话与单据": ["会话", "预置单据"]}[
                    line["证据来源"]
                ]
            ):
                raise ValueError("证据来源错误")
            for a in e["证据"]:
                if a["类型"] == "预置单据" and a["选择来源"] != line["选择来源"]:
                    raise ValueError("单据来源错误")
                if (
                    not datetime.fromisoformat(e["开始"])
                    <= datetime.fromisoformat(a["可见时刻"])
                    < datetime.fromisoformat(p["请求时刻"])
                ):
                    raise ValueError("证据时序错误")
            mode = e["证据"][0]["会话"]["轮次"][0]["输入形态"] if "会话" in kinds else None
            if e["载体路径"] != event_paths(line["证据来源"], mode):
                raise ValueError("载体错配")
    if any(e["子线"] not in lines for e in events.values()):
        raise ValueError("孤立事件")
