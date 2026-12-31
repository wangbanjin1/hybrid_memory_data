"""Resumable multi-batch runner to generate >= 2,000 new rolling evaluation sessions."""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import src.pipeline.rolling as rolling_mod
from src.pipeline.rolling import generate

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("run_eval_2k")

ROOT = Path(__file__).resolve().parents[1]
ROLLING_ROOT = ROOT / "runs" / "rolling"
PROGRESS_FILE = ROOT / ".cache" / "eval_2k_progress.json"


def _load_progress() -> dict:
    if PROGRESS_FILE.is_file():
        return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    return {
        "target_cases": 2000,
        "added_cases": 0,
        "added_users": 0,
        "added_events": 0,
        "batches": [],
        "next_seed": 2026123101,
    }


def _save_progress(state: dict) -> None:
    PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PROGRESS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(PROGRESS_FILE)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-cases", type=int, default=2000)
    parser.add_argument("--batch-users", type=int, default=20)
    parser.add_argument("--max-cases", type=int, default=10)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    if args.concurrency and args.concurrency > 0:
        orig_load = rolling_mod.load_config

        def _fast_load_config(*a, **kw):
            cfg = orig_load(*a, **kw)
            if isinstance(cfg.get("llm"), dict):
                cfg["llm"]["concurrency"] = args.concurrency
            return cfg

        rolling_mod.load_config = _fast_load_config
        logger.info("Runtime LLM concurrency boosted to %d (default.json unchanged)", args.concurrency)

    state = (
        {
            "target_cases": args.target_cases,
            "added_cases": 0,
            "added_users": 0,
            "added_events": 0,
            "batches": [],
            "next_seed": 2026123101,
        }
        if args.reset
        else _load_progress()
    )
    state["target_cases"] = args.target_cases
    _save_progress(state)

    logger.info(
        "Starting rolling eval generation: target=%d cases, already_added=%d cases (%d batches)",
        state["target_cases"],
        state["added_cases"],
        len(state["batches"]),
    )

    while state["added_cases"] < state["target_cases"]:
        seed = int(state["next_seed"])
        batch_idx = len(state["batches"]) + 1
        t0 = time.perf_counter()
        logger.info(
            "Launching sub-batch #%d: users=%d, max_cases=%d, seed=%d (progress %d/%d cases)",
            batch_idx,
            args.batch_users,
            args.max_cases,
            seed,
            state["added_cases"],
            state["target_cases"],
        )
        try:
            summary = generate(
                root=ROLLING_ROOT,
                count=args.batch_users,
                seed=seed,
                mode="use_llm",
                max_cases=args.max_cases,
            )
        except Exception as exc:
            logger.error("Sub-batch #%d (seed=%d) failed: %s; advancing seed and retrying...", batch_idx, seed, exc)
            state["next_seed"] = seed + 1
            _save_progress(state)
            time.sleep(3)
            continue

        elapsed = round(time.perf_counter() - t0, 1)
        b_cases = int(summary.get("batch_cases", 0))
        b_events = int(summary.get("batch_events", 0))
        state["added_cases"] += b_cases
        state["added_users"] += args.batch_users
        state["added_events"] += b_events
        state["next_seed"] = seed + 1
        state["batches"].append(
            {
                "sub_batch": batch_idx,
                "rolling_batch_id": summary.get("batch_id"),
                "seed": seed,
                "users": args.batch_users,
                "cases": b_cases,
                "events": b_events,
                "elapsed_s": elapsed,
            }
        )
        _save_progress(state)
        logger.info(
            "Sub-batch #%d DONE in %.1fs: +%d cases, +%d events | cumulative %d/%d cases (%d users)",
            batch_idx,
            elapsed,
            b_cases,
            b_events,
            state["added_cases"],
            state["target_cases"],
            state["added_users"],
        )

    logger.info(
        "Target reached! Total added: %d users, %d cases, %d events across %d batches.",
        state["added_users"],
        state["added_cases"],
        state["added_events"],
        len(state["batches"]),
    )


if __name__ == "__main__":
    main()
