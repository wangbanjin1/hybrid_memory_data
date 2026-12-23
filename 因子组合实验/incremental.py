"""Durable incremental planning. No generated conversations or model calls."""

import argparse
from collections import Counter
from itertools import combinations
import hashlib
import json
from pathlib import Path
import random
import sqlite3
import routing as r
from src.assessment_plan.unified_matcher import match_features

HERE = Path(__file__).resolve().parent
CODES = list(r.tasks)
EXP_EVIDENCE_BY_TASK = {
    CODES[i]: r.tree["任务审核"][i]["证据"]
    for i in range(len(CODES))
    if any(k.startswith("经验") and k[-1].isdigit() for k in r.tasks[CODES[i]]["history"])
}
GUIDES = {
    k: {r.paths[v] for v in vs}
    for k, vs in json.loads((HERE / "定向条件.json").read_text(encoding="utf8")).items()
}


def pool_codes(pool):
    return [c for c in CODES if c.startswith("E4_") == (pool == "holdout")]


def fingerprint(p):
    # Only structural choices count. Neither task labels nor run metadata add novelty.
    surface = ("故事线 / 初始状态 /","意图表达 / 话语铺垫 /", "意图表达 / 句式修饰 /", "意图表达 / 节奏噪声 /")
    key = [
        sorted(r.nodes[x]["路径"] for x in p["z"] if not r.nodes[x]["路径"].startswith(surface)),
        r.modes[p["mode"]],
        [[a, b, t, sorted(q)] for a, b, t, q, *_ in p["bind"]],
        [turn[0] for turn in p["turns"]],
    ]
    return hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()


def select(p, pool, counts, target=None, *, requests=1, events=20, days=365, ratio=None):
    f = p["f"]
    tree_ctx = {
        "exp_evidence_by_task": EXP_EVIDENCE_BY_TASK,
        "selected_node_names": {r.N(i) for i in p["z"]},
    }
    matched = match_features(f, dict(activity=p["act"], pool=pool), tree_context=tree_ctx)
    options = matched["feasible"]
    ids = {x["id"] for x in options}
    if not ids or (target and target not in ids):
        return []
    story = {k: v for k, v in f.items() if k in r.planner.HISTORY_KEYS}
    dep_ratio = ratio if ratio is not None else int(any(x["track"] == "依赖" for x in options))
    cap = dict(events=events, days=days, requests=requests, ratio=dep_ratio)
    if (
        r.planner.event_count(*r.planner.base_cost(story)) > cap["events"]
        or r.planner.span_days(story) > cap["days"]
    ):
        return []
    costs = {k: (0 if k == target else counts[k] + int(target is not None)) for k in ids}
    result = r.planner.solve(options, story, cap, r.planner.budget(cap), {"tasks": costs}, 10000)
    chosen = [x["id"] for x in result["selected"]]
    return chosen if not target or target in chosen else []


def draw(rng, target):
    if not target:
        return r.plan(rng, rng.randrange(len(r.modes)))
    modes = r.tasks[target]["modes"] or ["I1.1"]
    force = GUIDES[target]
    p = r.plan(rng, r.modes.index(rng.choice(modes)), guide=force)
    if not p or not force.issubset({a for leaf in p["z"] for a in r.chain[leaf]}):
        return None
    return p


def connect(path):
    db = sqlite3.connect(path, timeout=300)
    db.executescript("""
 CREATE TABLE IF NOT EXISTS batches(id INTEGER PRIMARY KEY,pool TEXT,seed INTEGER,size INTEGER,guided REAL,stats TEXT);
 CREATE TABLE IF NOT EXISTS plans(key TEXT PRIMARY KEY,batch INTEGER,state TEXT,target TEXT,tasks TEXT,payload TEXT);
 CREATE INDEX IF NOT EXISTS by_batch ON plans(batch);
 CREATE TABLE IF NOT EXISTS archives(name TEXT PRIMARY KEY,digest TEXT);
 """)
    with db:
        db.execute("BEGIN IMMEDIATE")
        for name in ("规划记录.json", "引导补充.json"):
            raw = (HERE / name).read_bytes()
            digest = "zero-v1:" + hashlib.sha256(raw).hexdigest()
            if db.execute(
                "SELECT 1 FROM archives WHERE name=? AND digest=?", (name, digest)
            ).fetchone():
                continue
            db.executemany(
                "INSERT OR IGNORE INTO plans VALUES (?,0,'excluded',NULL,'[]',NULL)",
                ((fingerprint(p),) for p in json.loads(raw)),
            )
            db.execute("INSERT OR REPLACE INTO archives VALUES (?,?)", (name, digest))
    return db


def counts_for(db, pool, states):
    counts = Counter()
    for state, tasks in db.execute(
        "SELECT state,tasks FROM plans JOIN batches ON batch=id WHERE pool=?", (pool,)
    ):
        if state in states:
            counts.update(json.loads(tasks))
    return counts


def pairs(p):
    keys = "历史范围 周期粒度 事件证据来源 偏好变化方式 业务数量 子业务类型 交互模式 P2 P3".split()
    return set(combinations([(k, str(p["f"][k])) for k in keys if k in p["f"]], 2))


def known_pairs(db, pool):
    seen = set()
    for (payload,) in db.execute(
        "SELECT payload FROM plans JOIN batches ON batch=id WHERE pool=? AND state IN ('pending','accepted')",
        (pool,),
    ):
        seen.update(pairs(json.loads(payload)))
    return seen


def generate(db, size, seed, pool, guided, attempts, *, requests=1, events=20, days=365):
    if size < 1 or not 0 <= guided <= 1 or attempts < 1:
        raise ValueError("批量、定向比例或尝试上限无效")
    with db:
        db.execute("BEGIN IMMEDIATE")
        batch = db.execute(
            "INSERT INTO batches(pool,seed,size,guided) VALUES (?,?,?,?)",
            (pool, seed, size, guided),
        ).lastrowid
        counts = counts_for(db, pool, {"pending", "accepted"})
        seen = known_pairs(db, pool)
        initial_pairs = len(seen)
        before = len(counts)
        combo_task_seen = set()
        for key_row, tasks_row in db.execute(
            "SELECT key,tasks FROM plans JOIN batches ON batch=id WHERE pool=? AND state IN ('pending','accepted')",
            (pool,),
        ):
            for t_id in json.loads(tasks_row):
                combo_task_seen.add((key_row, t_id))
        initial_combo_task = len(combo_task_seen)
        rng = random.Random(f"{seed}/{pool}/{batch}")
        stats = Counter()

        def candidate(target):
            stats["尝试"] += 1
            p = draw(rng, target)
            if not p:
                stats["未生成有效候选"] += 1
                return False
            key = fingerprint(p)
            if db.execute("SELECT 1 FROM plans WHERE key=?", (key,)).fetchone():
                stats["重复"] += 1
                return False
            selected = select(p, pool, counts, target, requests=requests, events=events, days=days)
            if not selected:
                stats["无可选任务或目标未入选"] += 1
                return False
            return key, selected, p

        def reserve(target, choice):
            key, selected, p = choice
            db.execute(
                "INSERT INTO plans VALUES (?,?,'pending',?,?,?)",
                (key, batch, target, json.dumps(selected), json.dumps(p, ensure_ascii=False)),
            )
            seen.update(pairs(p))
            counts.update(selected)
            for t_id in selected:
                combo_task_seen.add((key, t_id))
            stats["定向" if target else "自由"] += 1

        quota = round(size * guided)
        for _ in range(size - quota):
            window = []
            for _ in range(attempts):
                choice = candidate(None)
                if choice:
                    window.append(choice)
                if len(window) == (4 if guided else 1):
                    break
            if not window:
                break
            reserve(None, max(window, key=lambda x: len(pairs(x[2]) - seen)))
        # Give every missing task a turn before retrying difficult targets.
        tries = Counter()
        while stats["定向"] < quota and sum(tries.values()) < quota * attempts:
            choices = [
                c
                for c in pool_codes(pool)
                if (pool=="holdout" or not c.startswith("F3_")) and tries[c] < attempts * max(1, quota // len(pool_codes(pool)) + 1)
            ]
            if not choices:
                break
            target = min(choices, key=lambda c: (counts[c], tries[c], rng.random()))
            tries[target] += 1
            choice = candidate(target)
            if choice:
                reserve(target, choice)
        stats["新增两两取值含待验收"] = len(seen) - initial_pairs
        stats["累计两两取值含待验收"] = len(seen)
        result = {
            "批次": batch,
            "池": pool,
            "自由": stats["自由"],
            "定向": stats["定向"],
            **stats,
            "缺额": size - stats["自由"] - stats["定向"],
            "新增任务含待验收": len(counts) - before,
            "累计任务含待验收": len(counts),
            "三类覆盖账本": {
                "因子组合覆盖": {"新增两两取值": len(seen) - initial_pairs, "累计两两取值": len(seen)},
                "评测任务覆盖": {"新增任务数": len(counts) - before, "累计任务数": len(counts)},
                "因子组合与任务关联覆盖": {
                    "新增关联数": len(combo_task_seen) - initial_combo_task,
                    "累计关联数": len(combo_task_seen),
                },
            },
            "未覆盖": [c for c in pool_codes(pool) if not counts[c]],
        }
        db.execute("UPDATE batches SET stats=? WHERE id=?", (json.dumps(result), batch))
        return result


def review(db, batch, state, keys=()):
    if state not in ("accepted", "rejected") or batch < 1:
        raise ValueError("无效操作")
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows = dict(db.execute("SELECT key,state FROM plans WHERE batch=?", (batch,)))
        chosen = set(keys) if keys else {k for k, v in rows.items() if v == "pending"}
        if not rows or any(rows.get(k) not in ("pending", state) for k in chosen):
            raise ValueError("批次、组合编号或状态不符")
        return db.executemany(
            "UPDATE plans SET state=? WHERE key=? AND state='pending'", ((state, k) for k in chosen)
        ).rowcount


def status(db, pool):
    accepted = counts_for(db, pool, {"accepted"})
    live = counts_for(db, pool, {"accepted", "pending"})
    return {
        "池": pool,
        "组合数": dict(
            db.execute(
                "SELECT state,count(*) FROM plans JOIN batches ON batch=id WHERE pool=? GROUP BY state",
                (pool,),
            )
        ),
        "历史排除": db.execute("SELECT count(*) FROM plans WHERE batch=0").fetchone()[0],
        "已验收任务数": len(accepted),
        "含待验收任务数": len(live),
        "已验收次数": {k: accepted[k] for k in pool_codes(pool)},
        "尚未安排": [k for k in pool_codes(pool) if not live[k]],
    }


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--db", default=str(HERE / "coverage.sqlite3"))
    subs = cli.add_subparsers(dest="cmd", required=True)
    plan = subs.add_parser("plan")
    for sub in (plan, subs.add_parser("status")):
        sub.add_argument("--pool", choices=["regular", "holdout"], default="regular")
    plan.add_argument("--size", type=int, default=50)
    plan.add_argument("--seed", type=int, default=411)
    plan.add_argument("--guided", type=float)
    plan.add_argument("--attempts", type=int, default=120)
    plan.add_argument("--requests", type=int, default=1)
    plan.add_argument("--events", type=int, default=20)
    plan.add_argument("--days", type=int, default=365)
    for cmd in ("accept", "reject", "export"):
        sub = subs.add_parser(cmd)
        sub.add_argument("batch", type=int)
        if cmd == "export":
            sub.add_argument("file", type=Path)
        else:
            sub.add_argument("keys", nargs="*")
    a = cli.parse_args()
    db = connect(a.db)
    if a.cmd == "plan":
        guided = a.guided if a.guided is not None else (1 if a.pool == "holdout" else 0.4)
        out = generate(
            db, a.size, a.seed, a.pool, guided, a.attempts,
            requests=a.requests, events=a.events, days=a.days,
        )
    elif a.cmd == "status":
        out = status(db, a.pool)
    elif a.cmd == "export":
        if (
            a.batch <= 0
            or not db.execute("SELECT 1 FROM batches WHERE id=?", (a.batch,)).fetchone()
        ):
            cli.error("批次不存在")
        with a.file.open("x", encoding="utf8") as fp:
            for key, state, target, tasks, payload in db.execute(
                "SELECT key,state,target,tasks,payload FROM plans WHERE batch=? ORDER BY rowid",
                (a.batch,),
            ):
                print(
                    json.dumps(
                        dict(
                            key=key,
                            state=state,
                            target=target,
                            tasks=json.loads(tasks),
                            plan=json.loads(payload),
                        ),
                        ensure_ascii=False,
                    ),
                    file=fp,
                )
        out = {"文件": str(a.file)}
    else:
        out = {
            "变更数": review(
                db, a.batch, {"accept": "accepted", "reject": "rejected"}[a.cmd], a.keys
            )
        }
    print(json.dumps(out, ensure_ascii=False))
    db.close()


if __name__ == "__main__":
    main()
