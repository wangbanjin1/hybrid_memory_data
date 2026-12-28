"""从仓库根目录运行。默认只复用已保存审核记录，--live 才访问模型。"""

import csv
import json
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from src.assessment_plan.profile_trial import (
    CONFIG,
    Line,
    Plan,
    bind,
    load,
    match,
    materialize,
    objective,
    route_audit,
)
from src.pipeline.llm_client import DashScopeClient

OUT = Path("动态评测样本重构/分层组合与画像匹配")
MODEL = "qwen3.8-flash"
SYS = (
    "你是画像证据审核员。输入仅为匿名候选的匹配标志，业务偏好2为应用命中、1为仅"
    "类别、0为至少一个用途缺失；其余1支持0未证实。只审查合理性，不改变业务条件"
    "。仅允许在与首位事实和复用次数相同的候选中选一个，从1起，无候选选0。原始复"
    "用时合成设定留空。派生或全新合成时写一句假设性使用背景，保留应用、用途及时间"
    "，不增加身份、套餐、地名、主观容忍度或办理结果。说明需指出观测局限，活跃时间"
    '不证明具体应用在该时刻使用，卡顿不代表容忍度。只输出JSON，格式 {"结果'
    '":[{"序号":1,"推荐":1,"说明":"三十字以内","合成设定":'
    '""}]}。每条都回答。'
)


def plans():
    meeting = Line(
        "tencentmeeting", "会议", 10, 5, "对话与单据", 720, source="用户自主选择", memory=True
    )
    video = Line("youku_vod", "视频", 20, 2, "仅单据", 1080)
    game = Line("wangzherongyao_game", "游戏", 21, 2, "仅对话")
    return [
        Plan("空历史会议", (Line("tencentmeeting", "会议", 10, 0),)),
        Plan("主线刚达高频门槛", (meeting,)),
        Plan(
            "每周例会",
            (Line("dingtalk_meeting", "会议", 14, 4, "仅对话", cadence="周", memory=True),),
        ),
        Plan("会议与视频双线", (meeting, video)),
        Plan("会议加两条支线", (meeting, video, game)),
        Plan(
            "移动直播体验",
            (Line("douyin_live", "开直播", 19, 4, "对话与单据", 720, True, 50, True),),
            "short",
        ),
        Plan(
            "高频系统默认反例",
            (Line("youku_vod", "视频", 20, 6, "仅单据", 1080, source="系统默认", memory=True),),
        ),
        Plan("无匹配的文件传输", (Line("baidupan_file", "大文件传输", 14, 2, "仅对话"),)),
        Plan(
            "无匹配的云游戏",
            (Line("tencent_start_cloudgame", "云游戏", 21, 3, "对话与单据", 720, False, 50, True),),
        ),
    ]


def dump(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")


def summary(i, r):
    best = r["候选"][:1]
    return {
        "序号": i,
        "需求": r["条件"],
        "分流": best[0]["方式"] if best else "全新合成",
        "候选": [
            {
                "位次": n,
                "匹配": c["支持"],
                "允许选择": c["排序"] == best[0]["排序"] and c["复用次数"] == best[0]["复用次数"],
            }
            for n, c in enumerate(r["候选"], 1)
        ],
    }


def review(batch, live, client):
    file = OUT / ("语义审核" + str(batch[0]["序号"]) + ".json")
    if file.exists():
        prior = json.loads(file.read_text(encoding="utf8"))
        if prior["输入"] == batch and prior["指令"] == SYS and prior["模型"] == MODEL:
            return prior
    if not live:
        raise ValueError("缺对应版本的模型审核，请使用 --live")
    payload = json.dumps(batch, ensure_ascii=False)
    if len(payload) > 4200:
        raise ValueError("超出单批限制")
    before = client.usage.copy()
    res = client.call_json_sync(
        MODEL, SYS, payload, max_tokens=1000, temperature=0, tag="profile-review"
    )
    usage = {
        k: client.usage[k] - before[k]
        for k in ("prompt_tokens", "completion_tokens", "estimated_cost_rmb")
    }
    if not usage["prompt_tokens"] or not res:
        raise RuntimeError("无可核验模型响应")
    record = dict(输入=batch, 指令=SYS, 模型=MODEL, 输出=res, 用量=usage)
    dump(file.name, record)
    return record


def crosscheck(pool):
    rows = []
    for app, service, hour in (("tencentmeeting", "会议", 10), ("youku_vod", "视频", 20)):
        for n in (0, 5, 6):
            baseline = None
            for carrier in ("仅单据", "仅对话", "对话与单据") if n else ("仅单据",):
                plan = Plan("独立组合校验", (Line(app, service, hour, n, carrier),))
                candidates = match(plan, pool)
                if baseline is not None and baseline != candidates:
                    raise ValueError("载体干扰画像")
                baseline = candidates
                profile = bind(plan, candidates)
                for mode in ("自然语言", "半结构化表单", "结构化"):
                    for turns in (1, 2, 3):
                        story = materialize(plan, profile, mode, turns)
                        if story["画像"] != profile or story["客观规划"] != objective(plan):
                            raise ValueError("画像或规划漂移")
                        rows.append(
                            dict(
                                用途=service,
                                场次=n,
                                载体=carrier if n else None,
                                形态=mode,
                                轮数=turns,
                                召回=candidates["召回"],
                                前三=[x["序号"] for x in candidates["候选"]],
                            )
                        )
    return rows


def run(live=False):
    OUT.mkdir(parents=True, exist_ok=True)
    pool = load("data/raw/user_profiles.json")["users"]
    trial = plans()
    client = (
        DashScopeClient(
            {**CONFIG["llm"], "enable_cache": False, "max_retries": 1, "timeout_sec": 40},
            OUT / "cache",
        )
        if live
        else None
    )
    usage = Counter()
    records = []
    stats = []
    bills = Counter()
    for start in range(0, len(trial), 3):
        chunk = trial[start : start + 3]
        results = [match(p, pool, usage) for p in chunk]
        batch = [summary(i, r) for i, r in enumerate(results, start + 1)]
        if bills["estimated_cost_rmb"] > 2.7:
            raise RuntimeError("接近费用提醒上限")
        receipt = review(batch, live, client)
        bills.update(receipt["用量"])
        answers = receipt["输出"]["结果"]
        if len(answers) != len(batch):
            raise ValueError("批次缺项")
        for p, r, s, a in zip(chunk, results, batch, answers, strict=True):
            allowed = [c["位次"] for c in s["候选"] if c["允许选择"]] or [0]
            if a["序号"] != s["序号"] or a["推荐"] not in allowed or not a["说明"]:
                raise ValueError("越界或缺项")
            profile = bind(p, r, a)
            if profile["方式"] != "原始复用" and not profile["模型草案"]:
                raise ValueError("未提供假设")
            if profile["原表序号"]:
                usage[profile["原表序号"]] += 1
            story = materialize(p, profile)
            variants = []
            for mode in ("自然语言", "半结构化表单", "结构化"):
                for turns in (1, 2, 3):
                    v = materialize(p, profile, mode, turns)
                    if v["客观规划"] != objective(p) or v["画像"] != profile:
                        raise ValueError("表达反向改写")
                    variants.append(dict(输入形态=mode, 轮次=turns, 会话=v["评测点"][0]["会话"]))
            records.append(dict(输入=asdict(p), 召回=r, 规划=story, 同源变体=variants))
            stats.append(
                dict(
                    故事线=p.name,
                    画像数=r["扫描"],
                    召回=r["召回"],
                    画像来源=profile["方式"],
                    原表序号=profile["原表序号"],
                    子线=len(p.lines),
                    历史场次=len(story["事件"]),
                    证据条数=sum(len(e["证据"]) for e in story["事件"]),
                    评测点=len(story["评测点"]),
                    同源变体=len(variants),
                    语义审核=profile["语义复核"],
                    情境假设="、".join(
                        f"{x['小时']}时使用{x['应用']}进行{x['用途']}" for x in profile["情境假设"]
                    ),
                )
            )
    dump("组合校验.json", crosscheck(pool))
    used = {path for r in records for p in r["规划"]["评测点"] for path in p["核查"]["规划路径"]}
    rows = route_audit()
    for row in rows:
        row["九条基线评测点已使用"] = row["目标路径"] in used
    dump("结构可达性.json", rows)
    dump("规划与绑定.json", records)
    dump("用量.json", dict(bills))
    with (OUT / "试点总表.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(stats[0]))
        writer.writeheader()
        writer.writerows(stats)


if __name__ == "__main__":
    run("--live" in sys.argv)
