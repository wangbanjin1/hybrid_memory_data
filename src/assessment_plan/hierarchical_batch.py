"""Incremental planning on a stream of factor combinations. No automatic acceptance."""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .hierarchical_planner import plan_hierarchical_sample
from .planner import credited, key_for


def reserve(db, specs, limit):
    """Reserve unique validated histories and selected requests in a single transaction."""
    if limit < 1:
        raise ValueError("limit must be positive")
    db.execute("""CREATE TABLE IF NOT EXISTS hierarchical_plans(
      fingerprint TEXT PRIMARY KEY, pool TEXT, state TEXT, decisions TEXT, sample TEXT)""")
    with db:
        db.execute("BEGIN IMMEDIATE")
        by_pool = {}
        for pool, decisions in db.execute(
            "SELECT pool, decisions FROM hierarchical_plans WHERE state!='rejected' ORDER BY rowid"
        ):
            by_pool[pool] = credited(by_pool.get(pool, {}), json.loads(decisions))
        keys = []
        skipped = []
        for spec in specs:
            pool = spec.get("profile", {}).get("pool", "regular")
            coverage = by_pool.setdefault(pool, {})
            sample = plan_hierarchical_sample({**spec, "coverage": coverage})
            if not sample["validation"]["passed"]:
                skipped.append([spec["sample_id"], sample["validation"]["errors"]])
                continue
            decisions = sample["stage3_matching_selection"]["decisions"]
            turns = sample["eval_samples"]
            # Ignore title, sample ID, random seed, capacity, task names and presentation order.
            key = key_for(
                dict(
                    history=[
                        (
                            e["day_offset"],
                            e["event_type"],
                            e["business_scene"],
                            e["channel"],
                            e.get("处理反馈"),
                        )
                        for e in sample["stage4_history_events"]
                        if not e["is_checkpoint"]
                    ],
                    requests=sorted(
                        key_for([r["business_scene"], r["interaction"]])
                        for r in turns["independent_requests"] + turns["cross_session_requests"]
                    ),
                )
            )
            inserted = db.execute(
                "INSERT OR IGNORE INTO hierarchical_plans VALUES (?,?,'pending',?,?)",
                (key, pool, json.dumps(decisions), json.dumps(sample, ensure_ascii=False)),
            )
            if not inserted.rowcount:
                skipped.append([spec["sample_id"], "重复组合"])
                continue
            keys.append(key)
            by_pool[pool] = credited(coverage, decisions)
            if len(keys) == limit:
                break
        return {"reserved": keys, "shortage": limit - len(keys), "skipped": skipped}


def review(db, key, state):
    if state not in ("accepted", "rejected"):
        raise ValueError(state)
    with db:
        updated = db.execute(
            "UPDATE hierarchical_plans SET state=? WHERE fingerprint=? AND state='pending'",
            (state, key),
        )
        if not updated.rowcount:
            raise ValueError("记录不存在或已审核")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    subs = parser.add_subparsers(dest="action", required=True)
    plan = subs.add_parser("plan")
    plan.add_argument("specs", type=Path)
    plan.add_argument("--limit", type=int, default=10)
    for op in ("accept", "reject", "show"):
        subs.add_parser(op).add_argument("key")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db, timeout=60)) as db:
        if args.action == "plan":
            with args.specs.open(encoding="utf8") as f:
                print(
                    json.dumps(
                        reserve(db, (json.loads(s) for s in f if s.strip()), args.limit),
                        ensure_ascii=False,
                    )
                )
        elif args.action == "show":
            row = db.execute(
                "SELECT sample FROM hierarchical_plans WHERE fingerprint=?", (args.key,)
            ).fetchone()
            if not row:
                parser.error("未知组合")
            print(row[0])
        else:
            review(db, args.key, args.action + "ed")


if __name__ == "__main__":
    main()
