"""可重放的增量路由批次。离线见证和未审核结果都不能发布。"""

import argparse
import hashlib
import json
from collections import Counter
from scripts import intent_v3 as v
from scripts.routing_increment import current, delta
from scripts.routing_snapshot import publish_snapshot
from scripts.semantic_training import isolate, rows as read_rows
from scripts.routing_v3_planner import preview

BASE = v.ROOT / ".cache/intent-training/v3"
PILOT = v.OUT / "batch_20261230_175908"
REVIEW = v.ROOT / "experiments/routing_v3"


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def corrected():
    old = v.load(PILOT / "network.json")
    plans = v.pilot_plans()
    samples = [v.project(p, r["text"]) for p, r in zip(plans, old["samples"], strict=True)]
    return plans, samples


def repair():
    plans, data = corrected()
    quality = v.validate_v3(data, plans)
    for r in data:
        if "EXCLUDED" in {e["status"] for e in r["entities"]}:
            if not any(e["type"] == "none" for e in r["entity_relations"]):
                raise ValueError("缺少明确排除")
        if r["relation_masks"]["INHERIT"] == 1 and not any(
            e["type"] == "refers_to" for e in r["entity_relations"]
        ):
            raise ValueError("缺少继承证据")
    stats = Counter(str(value) for r in data for value in r["relation_masks"].values())
    v.save(
        REVIEW / "修订标注.json",
        dict(
            source=PILOT.name,
            stage="规则复核通过，未复用原批次的模型审核结果",
            quality=quality,
            relation_masks=dict(stats),
            samples=data,
        ),
    )
    print(quality, stats)


def select(count, seed, history=(), candidates=3):
    if candidates < 1:
        raise ValueError("候选批次数必须为正")
    options = []
    for k in range(seed, seed + candidates):
        plans = list(v.cohort(count, k, history))
        records = [v.project(p, preview(p)) for p in plans]
        quality = v.validate_v3(records, plans)
        growth = delta(history, records)
        scenes = Counter(i["scene"] for r in records for i in r["intents"])
        score = (
            len(scenes),
            quality["relation_types"],
            growth["added"],
            growth["new_pairs"],
            -max(scenes.values(), default=0),
        )
        options.append((score, k, plans, quality, growth))
    score, k, plans, quality, growth = max(options, key=lambda x: x[0])
    return plans, dict(
        count=count,
        seed=seed,
        selected_seed=k,
        history_size=len(history),
        quality=quality,
        candidate_scores=[dict(seed=x[1], score=x[0]) for x in options],
        delta=growth,
        structure=dict(Counter(v.project(p, preview(p))["structure"] for p in plans)),
    )


def review_one(p):
    for attempt in range(3):
        v.audit(p)
        v.label_review(p)
        errors = []
        for prefix in ("audit", v.review_prefix(v.review_job(p))):
            result = v.load(v.WORK / f"{prefix}-{p['number']:02}.json")["result"]
            if result.get("pass") is not True:
                errors.append(result.get("reason", "未通过"))
        if not errors:
            return
        if attempt < 2:
            v.render(p, errors)
    raise ValueError((p["number"], errors))


def approved(plans):
    records = []
    reviews = []
    for p in plans:
        row = v.record(p)
        labels = v.review_job(p)
        for prefix, job in [
            ("audit", dict(计划=v.prompt(p), 原文=row["text"])),
            (v.review_prefix(labels), labels),
        ]:
            response = v.load(v.WORK / f"{prefix}-{p['number']:02}.json")
            if (
                response["input"] != job
                or response["model"] != v.CFG["judge_model"]
                or response["result"].get("pass") is not True
                or not response["usage"]["calls_by_model"].get(response["model"])
            ):
                raise ValueError((row["id"], prefix, "复核未通过"))
            reviews.append(
                dict(id=row["id"], audit=prefix, model=response["model"], result=response["result"])
            )
        records.append(row)
    v.validate_v3(records, plans)
    return records, reviews


def run(mode, count, seed, candidates=3):
    if mode == "repair":
        return repair()
    active = current()
    if active["routing_schema"] == "semantic-v3-pilot":
        base_plans, history = corrected()
        if [r["text"] for r in active["samples"]] != [r["text"] for r in history]:
            raise ValueError("试点基线变化")
    else:
        base_plans, history = active["plans"], active["samples"]
    plans, report = select(count, seed, history, candidates)
    key = digest([active["batch_id"], plans, v.CFG["generator_model"], v.CFG["judge_model"]])
    v.WORK = BASE / key
    print(v.WORK, report, flush=True)
    v.save(v.WORK / "plans.json", plans)
    v.save(v.WORK / "report.json", report)
    if mode == "plan":
        return report
    if mode == "render":
        v.parallel(v.render, plans)
        return
    if mode == "review":
        v.parallel(review_one, plans)
        return approved(plans)[0]
    if mode not in ("stage", "publish"):
        raise ValueError("未知操作")
    rows, reviews = approved(plans)
    # 首次迁移需重新审核修订后的试点标签。保留原文，不能把旧审核冒充新结论。
    if active["routing_schema"] == "semantic-v3-pilot":
        original = v.load(PILOT / "network.json")
        for p, r in zip(base_plans, history, strict=True):
            if original["model"] != v.CFG["generator_model"]:
                raise ValueError("原批次渲染模型不一致")
            v.save(
                v.WORK / f"{p['number']:02}.json",
                dict(plan=p, text=r["text"], model=original["model"], source=PILOT.name),
            )
        if mode == "stage":
            for fn in (v.audit, v.label_review):
                v.parallel(fn, base_plans)
        old, prior_reviews = approved(base_plans)
        if old != history:
            raise ValueError("旧批次重标不一致")
    else:
        prior_reviews = active["reviews"]
    merged = history + rows
    full_plans = base_plans + plans
    quality = v.validate_v3(merged, full_plans)
    refs = [
        str(r["首轮输入"])
        for f in sorted((v.ROOT / "runs").glob("batch_*/session_inputs.jsonl"))
        for r in read_rows(f)
    ]
    if not refs:
        raise ValueError("无评测集隔离参照")
    isolation = isolate(merged, refs)
    batches = list(active["batches"])
    if active["routing_schema"] == "semantic-v3-pilot":
        batches = [dict(number=1, size=len(history), **delta([], history))]
    batches += [
        dict(
            number=len(active["batches"]) + 1,
            size=count,
            seed=report["selected_seed"],
            **delta(history, rows),
        )
    ]
    bundle = dict(
        version=3,
        routing_schema="semantic-v3",
        direction_schema="direction-v1",
        stage="双模型质检通过",
        model=v.CFG["generator_model"],
        tokenizer="实体跨度对齐",
        samples=merged,
        plans=full_plans,
        batches=batches,
        reviews=prior_reviews + reviews,
        quality=dict(
            quality,
            judge_model=v.CFG["judge_model"],
            semantic_passed=len(merged),
            annotation_passed=len(merged),
        ),
        isolation=isolation,
    )
    if mode == "stage":
        return v.save(v.WORK / "staged.json", bundle)
    if v.load(v.WORK / "staged.json") != bundle or current() != active:
        raise ValueError("暂存版本或基线变化")
    print(publish_snapshot(v.OUT, bundle))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["plan", "repair", "render", "review", "stage", "publish"])
    parser.add_argument("--count", type=int, default=50)
    parser.add_argument("--seed", type=int, default=1291)
    parser.add_argument("--candidates", type=int, default=3)
    run(**vars(parser.parse_args()))
