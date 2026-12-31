"""分批生成并双审，按候选编号保存检查点。"""

import json
import logging
import os
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from scripts import routing_v3_batch as b
from scripts.intent_training import grams
from src.pipeline.llm_client import DashScopeClient

v = b.v
WORK = b.BASE / "scale2057"
lock = threading.Lock()


def progress(*values):
    logging.getLogger(__name__).info(" ".join(map(str, values)))


class Meter(DashScopeClient):
    def _record_usage(self, model, p_tok, c_tok):
        prev = self.usage["estimated_cost_rmb"]
        super()._record_usage(model, p_tok, c_tok)
        cost = round(self.usage["estimated_cost_rmb"] - prev, 6)
        with lock, (WORK / f"usage-{os.getpid()}.jsonl").open("a", encoding="utf8") as f:
            f.write(json.dumps([model, p_tok, c_tok, cost]) + "\n")


def worker(p):
    n = p["number"]
    failed = WORK / f"reject-{n}.json"
    if failed.exists():
        return False
    try:
        v.render(p)
        b.review_one(p)
        b.approved([p])
    except ValueError as exc:
        v.save(failed, dict(reason=str(exc)))
        progress("reject", n, str(exc)[:100])
        return False
    return True


def baseline():
    return v.load(b.REVIEW / "合并验收版.json")


def plan(i, history):
    file = WORK / f"plan{i}.json"
    if not file.exists():
        ps, report = b.select(200, 2027 + i * 10, history)
        v.save(file, [ps, report])
    ps, report = v.load(file)
    assert len(history) == report["history_size"]
    history.extend(dict(v.project(p, b.preview(p)), negative_id=p.get("negative_id")) for p in ps)
    return ps


def generate(workers=36):
    v.WORK = WORK
    v.DashScopeClient = Meter
    history = baseline()["samples"]
    with ThreadPoolExecutor(workers) as pool:
        for i in range(10):
            ps = plan(i, history)
            if not i and not (WORK / "trial.json").exists():
                trial = list(pool.map(worker, ps[:12]))
                progress("trial", trial)
                if sum(trial) < 9:
                    raise ValueError("小批次复核未通过")
                v.save(WORK / "trial.json", trial)
            progress("batch", i)
            tasks = [pool.submit(worker, p) for p in ps]
            if i < 9:
                plan(i + 1, history.copy())
            progress("passed", i, sum(t.result() for t in tasks))


def repair_forms(start, end):
    v.WORK = WORK
    v.DashScopeClient = Meter
    v.validate_v3(baseline()["samples"], baseline()["plans"])
    for i in range(start, end):
        ps = v.load(WORK / f"plan{i}.json")[0]
        todo = []
        for p in ps:
            n = p["number"]
            if (WORK / f"reject-{n}.json").exists():
                continue
            try:
                v.record(p)
            except ValueError as exc:
                if "表单字段" not in str(exc):
                    raise
                todo.append(p)
                v.save(WORK / f"form-{n}.json", v.load(WORK / f"{n:02}.json"))
        progress("表单复查", i, len(todo))
        with ThreadPoolExecutor(20) as pool:
            progress("修订通过", sum(pool.map(worker, todo)))


def reserve():
    dest = WORK / "reserve.json"
    if not dest.exists():
        history = baseline()["samples"]
        for i in range(10):
            plan(i, history)
        ps = list(v.cohort(480, 3401, history))
        for k in sorted(v.NEGATIVES):
            ps.append(dict(ps[-1], number=ps[-1]["number"] + 1, negative_id=k))
        v.save(dest, ps)
    ps = v.load(dest)
    if not ps[-1].get("require"):
        for style in (
            "只说核心诉求，使用简短口语",
            "以追问办理条件的方式提出诉求",
            "用礼貌的咨询语气，先讲目的再交代原因",
        ):
            for k, item in sorted(v.NEGATIVES.items()):
                ps.append(
                    dict(
                        ps[-1],
                        number=ps[-1]["number"] + 1,
                        negative_id=k,
                        require=variant(item, style),
                    )
                )
        v.save(dest, ps)
    return ps


def variant(item, style):
    if item["layer"] == "通用域外" and "办理条件" in style:
        style = "说明具体用途，再用问句提出要求"
    return f"{item['hint']}。{style}，保留必要词，重写句子，不照抄提示。"


def shape(p):
    return v.project(p, b.preview(p))["structure"]


def refill(demand, workers=24):
    v.WORK = WORK
    v.DashScopeClient = Meter
    jobs = []
    for p in reserve():
        n = p["number"]
        if (WORK / f"reject-{n}.json").exists() or (WORK / f"used-{n}.json").exists():
            continue
        key = shape(p)
        if demand[key] > 0:
            jobs.append(p)
            demand[key] -= 1
    if sum(demand.values()):
        raise ValueError(f"备用计划不足 {demand}")
    progress("补充候选", len(jobs))
    with ThreadPoolExecutor(workers) as pool:
        for p, ok in zip(jobs, pool.map(worker, jobs), strict=True):
            if ok:
                v.save(WORK / f"used-{p['number']}.json", p)


def preliminary():
    demand = Counter()
    for i in range(10):
        for p in v.load(WORK / f"plan{i}.json")[0]:
            if (WORK / f"reject-{p['number']}.json").exists():
                demand[shape(p)] += 1
    demand.subtract(shape(v.load(path)) for path in WORK.glob("used-*.json"))
    refill(+demand)


class Similarity:
    """按二元字组建倒排索引，计算精确的最大 Jaccard 相似度。"""

    def __init__(self, texts=()):
        self.sizes = []
        self.index = {}
        self.high = 0
        for t in texts:
            self.add(t)

    def add(self, text):
        key = grams(text)
        for g in key:
            self.index.setdefault(g, []).append(len(self.sizes))
        self.sizes.append(len(key))

    def score(self, text):
        key = grams(text)
        c = Counter(i for g in key for i in self.index.get(g, ()))
        return max((n / (len(key) + self.sizes[i] - n) for i, n in c.items()), default=0)


def check_reviews(bundle):
    actual = Counter()
    for r in bundle["reviews"]:
        if r["model"] != v.CFG["judge_model"] or r["result"].get("pass") is not True:
            raise ValueError("复核结果不一致")
        actual[r["id"], r["audit"]] += 1
    expected = Counter((r["id"], a) for r in bundle["samples"] for a in ("audit", "checked"))

    # 复核前缀由业务适用规范决定。两种标注复核均计一次。
    def normalize(counts):
        result = Counter()
        for (sid, key), n in counts.items():
            result[sid, "checked" if key == "scoped" else key] += n
        return result

    if normalize(actual) != normalize(expected):
        raise ValueError("复核缺失或重复")


def stage():
    v.WORK = WORK
    bundle = baseline()
    check_reviews(bundle)
    refs = [
        str(r["首轮输入"])
        for f in sorted((v.ROOT / "runs").glob("batch_*/session_inputs.jsonl"))
        for r in b.read_rows(f)
    ]
    if not refs:
        raise ValueError("缺少评测集")
    test, train = Similarity(refs), Similarity()
    history = bundle["samples"]

    def accept(row):
        x, y = test.score(row["text"]), train.score(row["text"])
        if max(x, y) >= 0.8:
            return False
        test.high = max(x, test.high)
        train.high = max(y, train.high)
        train.add(row["text"])
        return True

    for r in history:
        if not accept(r):
            raise ValueError("基线相似度超限")
    quota = Counter({"单场景单意图": 640, "单场景多意图": 640, "多场景多意图": 640, "域外拒识": 80})
    for i in range(10):
        ps, report = v.load(WORK / f"plan{i}.json")
        if len(ps) != 200:
            raise ValueError("批次不完整")
        for p in ps:
            if (
                not (WORK / f"reject-{p['number']}.json").exists()
                and not (WORK / f"{p['number']}.json").exists()
            ):
                raise ValueError("尚未生成")
    near = []
    for i in range(11):
        if i == 10:
            ps = [p for p in reserve() if (WORK / f"used-{p['number']}.json").exists()]
            seed = 3401
        else:
            ps, report = v.load(WORK / f"plan{i}.json")
            seed = report["selected_seed"]
        batch = []
        for p in ps:
            n = p["number"]
            if (WORK / f"reject-{n}.json").exists():
                continue
            rows, reviews = b.approved([p])
            r = rows[0]
            if quota[r["structure"]] <= 0:
                continue
            if not accept(r):
                near.append(n)
                continue
            quota[r["structure"]] -= 1
            batch.append(r)
            bundle["plans"].append(p)
            bundle["reviews"].extend(reviews)
        if batch:
            bundle["batches"].append(
                dict(
                    number=len(bundle["batches"]) + 1,
                    size=len(batch),
                    seed=seed,
                    **b.delta(history, batch),
                )
            )
            history.extend(batch)
        progress("累计", len(history))
    if sum(quota.values()):
        progress("缺口", quota)
        return quota
    check_reviews(bundle)
    quality = v.validate_v3(history, bundle["plans"])
    bundle["quality"] = dict(
        quality,
        judge_model=v.CFG["judge_model"],
        semantic_passed=len(history),
        annotation_passed=len(history),
    )
    bundle["isolation"] = dict(
        reference_count=len(refs),
        threshold=0.8,
        max_similarity={"评测集": round(test.high, 4), "训练集内部": round(train.high, 4)},
    )
    progress(bundle["quality"], bundle["isolation"], near)
    v.save(WORK / "near.json", near)
    v.save(WORK / "staged.json", bundle)
    return quota


def finish():
    for _ in range(6):
        gaps = stage()
        if not sum(gaps.values()):
            return
        refill(gaps)
    raise ValueError("尚有未补足样本")


def publish():
    bundle = v.load(WORK / "staged.json")
    active = b.current()
    if active["batch_id"] != b.PILOT.name:
        raise ValueError("活动版本已变更")
    check_reviews(bundle)
    if (
        len(bundle["samples"]) != 2057
        or sum(stage().values())
        or v.load(WORK / "staged.json") != bundle
    ):
        raise ValueError("暂存内容变化")
    if b.current() != active:
        raise ValueError("发布前基线变化")
    progress(b.publish_snapshot(v.OUT, bundle))


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["generate", "finish", "publish"])
    args = parser.parse_args()
    {"generate": generate, "finish": finish, "publish": publish}[args.action]()
