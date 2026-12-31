"""Losslessly migrate legacy ticket record_id (EXP<ts><seq>) to globally unique EXP_<uid>_<ts>_<seq>.

Updates all existing evaluation batches under runs/batch_* (eval_ground_truth,
agent_inputs, session_inputs.jsonl) and runs/rolling/* (eval_gt.jsonl, agent_view.jsonl)
atomically, preserving exact cross-file consistency and verifying 0 duplicates globally.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from collections import Counter
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("migrate_ticket_record_ids")

ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = ROOT / "runs"
LEGACY_RID_RE = re.compile(r"^EXP(\d{14})(\d{2,})$")


def _upgrade_rid(value: str, uid: str) -> str:
    m = LEGACY_RID_RE.fullmatch(value)
    if not m:
        return value
    return f"EXP_{uid}_{m.group(1)}_{m.group(2)}"


def _rewrite_obj(obj: Any, uid: str, stats: Counter[str]) -> Any:
    if isinstance(obj, dict):
        return {k: _rewrite_obj(v, uid, stats) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_rewrite_obj(it, uid, stats) for it in obj]
    if isinstance(obj, str) and LEGACY_RID_RE.fullmatch(obj):
        stats["rewritten_refs"] += 1
        return _upgrade_rid(obj, uid)
    return obj


def _migrate_jsonl(path: Path, uid_key: str, apply: bool, stats: Counter[str]) -> int:
    raw = path.read_text(encoding="utf-8")
    out_lines: list[str] = []
    changed = 0
    for line in raw.splitlines(keepends=True):
        if not line.strip():
            out_lines.append(line)
            continue
        ending = line[len(line.rstrip("\r\n")) :]
        obj = json.loads(line)
        uid = str(obj.get(uid_key) or obj.get("persona_id") or obj.get("user_id") or "").strip()
        if not uid:
            raise ValueError(f"Missing user id in {path}")
        before_refs = stats["rewritten_refs"]
        new_obj = _rewrite_obj(obj, uid, stats)
        if stats["rewritten_refs"] > before_refs:
            changed += 1
        out_lines.append(json.dumps(new_obj, ensure_ascii=False) + ending)
    new_raw = "".join(out_lines)
    if changed and apply:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(new_raw, encoding="utf-8")
        tmp.replace(path)
        stats["files_updated"] += 1
    return changed


def audit_global_uniqueness() -> tuple[int, int, list[tuple[str, int]]]:
    """Verify every ticket_payload.record_id across all runs/batch_* is globally unique."""
    counts: Counter[str] = Counter()
    for bdir in sorted(RUNS_DIR.glob("batch_*")):
        if not bdir.is_dir():
            continue
        for p in sorted((bdir / "eval_ground_truth").glob("*.jsonl")):
            for line in p.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                story = json.loads(line)
                uid = str(story.get("persona_id") or "")
                for ev in story.get("stage_a_events", []):
                    tp = ev.get("ticket_payload") or {}
                    rid = str(tp.get("record_id") or "").strip()
                    if rid:
                        if LEGACY_RID_RE.fullmatch(rid):
                            raise ValueError(f"Legacy record_id remains in {p}: {rid}")
                        if uid and f"_{uid}_" not in rid:
                            raise ValueError(f"record_id missing uid {uid}: {rid}")
                        counts[rid] += 1
    dups = [(k, v) for k, v in counts.items() if v > 1]
    return sum(counts.values()), len(counts), dups


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Write changes to disk")
    args = parser.parse_args()

    stats: Counter[str] = Counter()
    targets: list[tuple[Path, str]] = []
    for bdir in sorted(RUNS_DIR.glob("batch_*")):
        if not bdir.is_dir():
            continue
        for sub in ("eval_ground_truth", "agent_inputs"):
            d = bdir / sub
            if d.is_dir():
                for p in sorted(d.glob("*.jsonl")):
                    targets.append((p, "persona_id"))
        si = bdir / "session_inputs.jsonl"
        if si.is_file():
            targets.append((si, "故事线"))

    rolling_dir = RUNS_DIR / "rolling"
    if rolling_dir.is_dir():
        for p in sorted(rolling_dir.glob("*/*.jsonl")):
            if p.name in ("eval_gt.jsonl", "agent_view.jsonl"):
                targets.append((p, "persona_id"))

    for path, uid_key in targets:
        _migrate_jsonl(path, uid_key, args.apply, stats)

    logger.info(
        "Migration %s: scanned=%d files, updated=%d files, rewritten_refs=%d",
        "APPLIED" if args.apply else "DRY-RUN",
        len(targets),
        stats["files_updated"],
        stats["rewritten_refs"],
    )
    if args.apply:
        total, unique, dups = audit_global_uniqueness()
        logger.info("Global audit: total_tickets=%d, unique=%d, duplicates=%d", total, unique, len(dups))
        if dups:
            raise ValueError(f"Duplicate ticket record_ids remain: {dups[:5]}")


if __name__ == "__main__":
    main()
