"""Migrate runs/rolling/index.sqlite3 ledger state to the current factor tree version.

Recomputes ``state["version"]``, ``state["coverage"]`` (leaves, pairs, tasks bitmasks),
and ``state["recent_leaf_masks"]`` losslessly from all stored ``samples.factor_paths``
and ``eval_cases.task_id`` under the current ``因子树/因子树.json``.
"""

from __future__ import annotations

from contextlib import closing
import hashlib
import json
import logging
import shutil
import sqlite3
from pathlib import Path

from src.assessment_plan.sampling_scheduler import LEAVES, PAIRS, rt
from src.pipeline.rolling_diversity import TASKS

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]


def migrate_ledger(rolling_dir: Path = ROOT / "runs" / "rolling", *, preserve_planned_tasks: bool = False) -> dict[str, int | str]:
    db_path = rolling_dir / "index.sqlite3"
    if not db_path.is_file():
        raise FileNotFoundError(f"账本不存在: {db_path}")

    new_version = hashlib.sha256(json.dumps(list(rt.paths)).encode()).hexdigest()
    bak_path = rolling_dir / f"index.sqlite3.bak_{new_version[:8]}"
    if not bak_path.exists():
        shutil.copy2(db_path, bak_path)

    with closing(sqlite3.connect(db_path)) as db:
        last = db.execute("SELECT rowid, id, state FROM batches ORDER BY rowid DESC LIMIT 1").fetchone()
        if not last:
            raise ValueError("batches 表为空，无需迁移")
        rowid, bid, raw_state = last
        state = json.loads(raw_state)
        old_version = state.get("version", "")
        if old_version == new_version:
            logger.info("Ledger already at current version %s", new_version[:12])
            return {"status": "already_current", "version": new_version[:12]}

        leaf_cov = 0
        pair_cov = 0
        recent: list[int] = []
        sample_count = 0
        for (paths_json,) in db.execute("SELECT factor_paths FROM samples ORDER BY rowid ASC"):
            sample_count += 1
            z = {
                rt.paths[p]
                for p in json.loads(paths_json)
                if p in rt.paths and rt.paths[p] in LEAVES
            }
            lmask = sum(1 << i for i in z)
            active = {j for leaf in z for j in rt.chain[leaf]}
            pmask = sum(1 << i for i, (a, b) in enumerate(PAIRS) if a in active and b in active)
            leaf_cov |= lmask
            pair_cov |= pmask
            if lmask:
                recent.append(lmask)
        recent = recent[-64:]

        covered_tasks = {r[0] for r in db.execute("SELECT DISTINCT task_id FROM eval_cases")}
        covered_tasks.update(k for k, v in (state.get("task_counts") or {}).items() if v)
        # Existing planned task bits and observed case IDs are different signals.
        # A path-only migration preserves the planned mask when task order is unchanged.
        task_cov = (state["coverage"][2] if preserve_planned_tasks else
                    sum(1 << i for i, t in enumerate(TASKS) if t in covered_tasks))

        state["version"] = new_version
        state["coverage"] = [leaf_cov, pair_cov, task_cov]
        state["recent_leaf_masks"] = recent

        db.execute("UPDATE batches SET state=? WHERE rowid=?", (json.dumps(state), rowid))
        db.commit()

    logger.info(
        "Migrated rolling ledger %s -> %s (samples=%d, leaves=%d, pairs=%d, tasks=%d)",
        old_version[:12],
        new_version[:12],
        sample_count,
        leaf_cov.bit_count(),
        pair_cov.bit_count(),
        task_cov.bit_count(),
    )
    return {
        "status": "migrated",
        "old_version": old_version[:12],
        "new_version": new_version[:12],
        "samples": sample_count,
        "covered_leaves": leaf_cov.bit_count(),
        "covered_pairs": pair_cov.bit_count(),
        "covered_tasks": task_cov.bit_count(),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--preserve-planned-tasks", action="store_true",
                        help="仅在任务标识与顺序均未变化的因子树迁移中保留原规划任务覆盖")
    res = migrate_ledger(preserve_planned_tasks=parser.parse_args().preserve_planned_tasks)
    logger.info("Result: %s", json.dumps(res, ensure_ascii=False))
