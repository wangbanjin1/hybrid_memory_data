"""从通用候选调度、业务参数池和历史组合生成可复放的语义计划。"""

from collections import Counter
from random import Random
from scripts.routing_pool import Planner, OPS
from scripts.semantic_training import MATERIAL, SLOT, schedule
from scripts.intent_v3 import (
    CLOUD,
    POWER,
    DOMAIN,
    NEGATIVES,
    REL,
    SIGN,
    SCENES_CN,
    field,
    metric,
    physical,
    project,
)

SERVICES = {v: k for k, v in SCENES_CN.items()}
PREFIX = {
    "字幕首字时延": "首字时延不超过",
    "首包响应": "首包响应不超过",
    "额外延迟": "额外延迟不超过",
    "摘要篇幅": "约",
    "接管时间": "耗时小于",
    "触发电量": "电量",
}
MODES = {"无体验参数", "单上限", "单下限", "排除替换", "区间"}
STYLES = ("简短口语", "直接说明", "礼貌请求", "半结构化表单")


def value(spec):
    k, v, op, norm, unit, role = (spec.split("|") + [""] * 4)[:6]
    return field(
        k, v, canonical=norm or v, comparison=op or "=", norm_unit=unit, role=role or "指定"
    )


def clause(planner, index, occupied, relation, pos, rng):
    domain, scene, source, _ = MATERIAL[index]
    modes = MODES
    if relation in ("SHARE", "INHERIT"):
        modes = {"单上限"} if pos == 0 else {"无体验参数"}
    raw = planner.choose(scene, SLOT.findall(source), occupied, modes=modes)
    fields = []
    for spec in SLOT.findall(raw):
        f = value(spec)
        k = f["kind"]
        if not domain and k == "操作":
            # 旧操作短语混有业务名称，拆成可独立投影的业务和动作。
            action = rng.choice(["保障", "加速"])
            fields.extend([field("业务", SERVICES[scene]), field("操作", action)])
            if scene in ("直播", "文件传输"):
                fields.append(field("传输方向", "上行"))
        elif not domain and k in ("时延", "上行速率", "分辨率"):
            op = f["comparison"]
            word = "改成" if op == "=" else OPS[op]
            fields.append(metric(k, f["canonical"], word))
        else:
            if k in PREFIX:
                f.update(value=PREFIX[k] + f["value"], whole=True)
            fields.append(f)
    return dict(scene=scene, domain=(DOMAIN, CLOUD, POWER)[domain], label="新建", fields=fields)


def preview(p):
    """纯计算用的跨度见证，不发布为用户语料。"""
    if not p["group"]:
        return NEGATIVES[p["negative_id"]]["hint"]
    sep = "：" if p["style"] == "半结构化表单" else "，"
    words = ["请"] if p["style"] == "礼貌请求" else []
    words.extend(f["value"] for f in p["shared"])
    for j, g in enumerate(p["group"][::-1] if p["relation"] == "DURING" else p["group"]):
        if j:
            words.append("沿用前一项的时延" if p["relation"] == "INHERIT" else SIGN[p["relation"]])
        words.extend(f["value"] for f in g["fields"])
    return sep.join(words) + "。"


def history_key(sig):
    # v2 的操作短语同时包含业务和动作，v3 分开标注。比较业务参数时排除表层措辞与顺序。
    scene, fields = sig
    if scene not in SERVICES:
        return scene, tuple(sorted(fields, key=str))
    return scene, tuple(
        sorted(
            (
                f
                for f in fields
                if f[0] not in ("业务", "操作")
                and not (scene in ("直播", "文件传输") and f[:2] == ("传输方向", "上行"))
            ),
            key=str,
        )
    )


def generate(count, seed, history=()):
    if count < 1:
        raise ValueError("数量必须为正")
    rng = Random(seed)
    history = list(history)
    planner = Planner(rng, history, history_key=history_key)
    rels = Counter(e["type"] for r in history for e in r.get("intent_relations", []))
    seen = {r["text"] for r in history}
    used = {r.get("negative_id") for r in history}
    negatives = sorted(NEGATIVES, key=lambda k: (k in used, rng.random()))
    quotas = [count // 3] * 3
    for i in range(count % 3):
        quotas[i] += 1
    refusals = min(round(count * 0.04), len(negatives))
    for _ in range(refusals):
        idx = max(range(3), key=quotas.__getitem__)
        quotas[idx] -= 1
    offset = max(
        [int(r["id"].split("-")[-1]) for r in history if r["id"].startswith("v3-routing-")] + [0]
    )
    made = 0
    for cycle in range(10 + count // 4):
        if not sum(quotas):
            break
        for indexes, time, _ in schedule(seed + cycle, history):
            shape = (
                0
                if len(indexes) == 1
                else 1
                if MATERIAL[indexes[0]][0] == MATERIAL[indexes[1]][0]
                else 2
            )
            if not quotas[shape]:
                continue
            possible = list(REL)
            if not all(
                MATERIAL[i][1] in ("视频会议", "音视频通话", "视频点播", "手机游戏")
                for i in indexes
            ):
                possible = [x for x in possible if x not in ("SHARE", "INHERIT")]
            rel = min(possible, key=lambda k: (rels[k], rng.random())) if shape else None
            occupied = set()
            groups = [clause(planner, i, occupied, rel, j, rng) for j, i in enumerate(indexes)]
            if shape:
                acts = [f for g in groups for f in g["fields"] if f["kind"] == "操作"]
                if acts[0]["value"] == acts[1]["value"] and groups[1]["domain"] == DOMAIN:
                    acts[1]["value"] = "加速" if acts[0]["value"] == "保障" else "保障"
            if shape == 0 and groups[0]["scene"] == "视频会议" and rng.random() < 0.35:
                g = groups[0]
                op, k, v = rng.choice(
                    [
                        ("INCREASE", "延长", "半小时"),
                        ("DECREASE", "缩短", "15分钟"),
                        ("REPLACE", "改成", "双向"),
                        ("DELETE", "取消", "时延限制"),
                    ]
                )
                g.update(
                    prior=dict(
                        应用=next(
                            (f["value"] for f in g["fields"] if f["kind"] == "应用"), "腾讯会议"
                        ),
                        业务="视频会议",
                        持续时间=60,
                        时延=50,
                        传输方向="下行",
                    ),
                    change=op,
                    label="修改",
                    fields=[
                        field(
                            "指代", rng.choice(["这场会", "刚才的会议", "原来的会议", "这次会议"])
                        ),
                        field("操作", k),
                        field({"DELETE": "指标", "REPLACE": "传输方向"}.get(op, "持续时长"), v),
                    ],
                )
                time = ""
            if rel in ("BEFORE", "DURING", "OVERLAP", "DEPENDS_ON"):
                time = ""
            shared = [value(v) for v in SLOT.findall(time)]
            if rel in ("SHARE", "INHERIT"):
                latency = next((f for f in groups[0]["fields"] if f["kind"] == "时延"), None)
                if not latency:
                    continue
                if rel == "SHARE":
                    groups[0]["fields"].remove(latency)
                    shared.append(latency)
            p = dict(
                number=offset + made + 1,
                group=groups,
                shared=shared,
                relation=rel,
                style=rng.choice(STYLES),
                time_phrase=SLOT.sub(lambda m: m[1].split("|")[1], time),
                generic=True,
            )
            if groups[0].get("prior"):
                p["style"] = "直接说明"
            text = preview(p)
            if text in seen:
                continue
            try:
                for g in groups:
                    physical(g)
                project(p, text)
            except ValueError as exc:
                # 纯文本无法唯一投影时换候选，规则或代码错误直接返回。
                if str(exc) not in {f["value"] for g in groups for f in g["fields"]} | {"重叠"}:
                    raise
                continue
            seen.add(text)
            quotas[shape] -= 1
            made += 1
            if rel:
                rels[rel] += 1
            yield p
    if sum(quotas):
        raise ValueError(f"可唯一标注的候选不足，剩余各层数量 {quotas}")
    for k in negatives[:refusals]:
        made += 1
        yield dict(
            number=offset + made,
            group=[],
            shared=[],
            relation=None,
            style="直接说明",
            negative_id=k,
            generic=True,
        )
