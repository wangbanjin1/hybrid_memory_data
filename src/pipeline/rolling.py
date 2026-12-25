"""Rolling coverage ledger and dual-granularity (eval cases + history events) selection/export."""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from shutil import rmtree
from typing import Any
from uuid import uuid4

from openpyxl import Workbook

from src.assessment_plan.sampling_scheduler import LEAVES, rt, schedule
from src.pipeline.config import REPO_ROOT, load_config
from src.pipeline.hierarchical_adapter import export_hierarchical_pilot
from src.pipeline.rolling_adapter import adapt_route, render_routes
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)
TREE = REPO_ROOT / "因子树" / "因子树.json"


def tree_nodes() -> list[dict[str, Any]]:
    def visit(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"name": n["名称"], "path": n["路径"], "children": visit(n["子项"])} for n in nodes]

    return visit(json.loads(TREE.read_text("utf-8-sig"))["维度"])


def valid_paths() -> set[str]:
    def walk(nodes: list[dict[str, Any]]):
        for node in nodes:
            yield node["path"]
            yield from walk(node["children"])

    return set(walk(tree_nodes()))


def matches(paths: list[str], all_of=(), any_of=(), exclude=()) -> bool:
    def hit(prefix: str) -> bool:
        return any(p == prefix or p.startswith(prefix + " / ") for p in paths)

    return (
        all(map(hit, all_of))
        and (not any_of or any(map(hit, any_of)))
        and not any(map(hit, exclude))
    )


def _choose(seed: int, count: int, seen: set[str], coverage: list[int], counts: list[int]):
    stream = schedule(seed, window=12)
    pool = []
    for _ in range(count):
        while len(pool) < 16:
            sample = next(stream)
            fp = hashlib.sha256(json.dumps(sample.fingerprint).encode()).hexdigest()
            if fp not in seen:
                pool.append((sample, fp))

        def score(entry):
            s = entry[0]
            gain = (
                7 * (s.leaves & ~coverage[0]).bit_count()
                + 3 * (s.pairs & ~coverage[1]).bit_count()
                + 6 * (s.tasks & ~coverage[2]).bit_count()
            )
            return -counts[min(s.k, 3)], gain

        best = max(range(len(pool)), key=lambda i: score(pool[i]))
        sample, fp = pool.pop(best)
        counts[min(sample.k, 3)] += 1
        seen.add(fp)
        for i, mask in enumerate((sample.leaves, sample.pairs, sample.tasks)):
            coverage[i] |= mask
        yield sample, fp


def _connect(root: Path) -> sqlite3.Connection:
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "index.sqlite3")
    db.execute("CREATE TABLE IF NOT EXISTS batches (id TEXT PRIMARY KEY, summary TEXT, state TEXT)")
    db.execute(
        """CREATE TABLE IF NOT EXISTS samples (
        fingerprint TEXT PRIMARY KEY, batch_id TEXT, factor_paths TEXT,
        agent_pos INTEGER, gt_pos INTEGER)"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS eval_cases (
        case_id TEXT PRIMARY KEY, sample_fp TEXT, batch_id TEXT, task_id TEXT,
        input_modality TEXT, factor_paths TEXT, case_idx INTEGER)"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS history_events (
        node_id TEXT PRIMARY KEY, sample_fp TEXT, batch_id TEXT, carrier TEXT,
        input_modality TEXT, factor_paths TEXT, event_idx INTEGER)"""
    )
    return db


def batches(root: Path) -> list[dict[str, Any]]:
    with closing(_connect(root)) as db:
        return [
            json.loads(r[0]) for r in db.execute("SELECT summary FROM batches ORDER BY rowid DESC")
        ]


def generate(
    root: Path,
    count: int = 10,
    seed: int = 42,
    mode: str = "dry_run",
    max_cases: int = 4,
) -> dict[str, Any]:
    if not 1 <= count <= 500 or mode not in ("dry_run", "use_llm"):
        raise ValueError("批次大小应为 1–500，模式应为 dry_run 或 use_llm")
    if not 1 <= max_cases <= 6:
        raise ValueError("每样本最多题数应为 1–6")
    paths = valid_paths()
    if paths != set(rt.paths):
        raise ValueError("因子树已更新，请重启服务以重新载入调度器")
    version = hashlib.sha256(json.dumps(list(rt.paths)).encode()).hexdigest()

    with closing(_connect(root)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        last = db.execute("SELECT state FROM batches ORDER BY rowid DESC LIMIT 1").fetchone()
        state: dict[str, Any] = (
            json.loads(last[0])
            if last
            else {"version": version, "coverage": [0] * 3, "counts": [0] * 4, "task_counts": {}}
        )
        if state["version"] != version:
            raise ValueError("历史账本的因子树版本不同，请先迁移账本")
        coverage: list[int] = state["coverage"]
        task_counts: dict[str, int] = dict(state.get("task_counts", {}))
        seen = {r[0] for r in db.execute("SELECT fingerprint FROM samples")}
        bid = uuid4().hex

        rows: list[dict[str, Any]] = []
        for i, (s, fp) in enumerate(_choose(seed, count, seen, coverage, state["counts"]), 1):
            row = adapt_route(s, f"{bid}_{i:04}", fp, max_cases=max_cases, task_counts=task_counts)
            for c in row["stage_b_eval_cases"]:
                tid = c["task_id"]
                task_counts[tid] = task_counts.get(tid, 0) + 1
            rows.append(row)
        state["task_counts"] = task_counts

        if mode == "use_llm":
            render_routes(rows)

        total_cases_batch = sum(len(r["stage_b_eval_cases"]) for r in rows)
        total_events_batch = sum(len(r["stage_a_events"]) for r in rows)
        prev_cases = db.execute("SELECT COUNT(*) FROM eval_cases").fetchone()[0]
        prev_events = db.execute("SELECT COUNT(*) FROM history_events").fetchone()[0]

        summary = {
            "batch_id": bid,
            "created_at": datetime.now(UTC).isoformat(),
            "mode": mode,
            "seed": seed,
            "count": count,
            "max_cases": max_cases,
            "batch_cases": total_cases_batch,
            "batch_events": total_events_batch,
            "total": len(seen),
            "total_cases": prev_cases + total_cases_batch,
            "total_events": prev_events + total_events_batch,
            "leaves": coverage[0].bit_count(),
            "leaf_total": len(LEAVES),
            "pairs": coverage[1].bit_count(),
            "tasks": len(task_counts),
        }
        # Extract per-event index paths before exporting clean JSONL (keeps Excel <32k)
        event_index_paths: list[list[list[str]]] = []
        for r in rows:
            ev_ps: list[list[str]] = []
            for ev in r["stage_a_events"]:
                ev_ps.append(ev.pop("_index_paths", []))
            event_index_paths.append(ev_ps)

        folder = root / bid
        folder.mkdir()
        try:
            manifest = export_hierarchical_pilot(
                folder, rows, BusinessRuleEngine(load_config()["business_rules"]), {"mode": mode}
            )
            if not manifest["dual_view_isolation_passed"]:
                raise ValueError(f"双视图隔离检查失败: {manifest['dual_view_isolation_errors']}")
            with (
                (folder / "agent_view.jsonl").open("rb") as agent,
                (folder / "eval_gt.jsonl").open("rb") as gold,
            ):
                for r_idx, gt in enumerate(rows):
                    a_pos, g_pos = agent.tell(), gold.tell()
                    db.execute(
                        "INSERT INTO samples VALUES (?,?,?,?,?)",
                        (
                            gt["fingerprint"],
                            bid,
                            json.dumps(gt["factor_paths"], ensure_ascii=False),
                            a_pos,
                            g_pos,
                        ),
                    )
                    for c_idx, case in enumerate(gt["stage_b_eval_cases"]):
                        db.execute(
                            "INSERT INTO eval_cases VALUES (?,?,?,?,?,?,?)",
                            (
                                case["case_id"],
                                gt["fingerprint"],
                                bid,
                                case["task_id"],
                                case.get("input_modality", "natural_language"),
                                json.dumps(gt["factor_paths"], ensure_ascii=False),
                                c_idx,
                            ),
                        )
                    for e_idx, ev in enumerate(gt["stage_a_events"]):
                        ev_p = event_index_paths[r_idx][e_idx]
                        db.execute(
                            "INSERT INTO history_events VALUES (?,?,?,?,?,?,?)",
                            (
                                ev["node_id"],
                                gt["fingerprint"],
                                bid,
                                ev.get("carrier", "dialogue"),
                                ev.get("input_modality", "natural_language"),
                                json.dumps(ev_p, ensure_ascii=False),
                                e_idx,
                            ),
                        )
                    agent.readline()
                    gold.readline()
            data = json.dumps(summary, ensure_ascii=False)
            (folder / "batch.json").write_text(data, "utf-8")
            db.execute("INSERT INTO batches VALUES (?,?,?)", (bid, data, json.dumps(state)))
            db.commit()
        except Exception:
            rmtree(folder, ignore_errors=True)
            raise
        logger.info(
            "Rolling batch %s done: %d samples, %d cases, %d history events",
            bid[:8],
            count,
            total_cases_batch,
            total_events_batch,
        )
        return summary


def _read_sample_pair(root: Path, bid: str, agent_pos: int, gt_pos: int) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for key, pos in (("agent_view", agent_pos), ("eval_gt", gt_pos)):
        with (root / bid / f"{key}.jsonl").open("rb") as src:
            src.seek(pos)
            row[key] = json.loads(src.readline())
    row["sample_id"] = row["agent_view"]["persona_id"]
    return row


def select(
    root: Path,
    *,
    target: str = "samples",
    batch_id: str | None = None,
    all_of=(),
    any_of=(),
    exclude=(),
    offset: int = 0,
    limit: int | None = None,
) -> dict[str, Any]:
    if target not in ("samples", "cases", "events"):
        raise ValueError("target 仅支持 samples / cases / events")
    unknown = set(all_of).union(any_of, exclude) - valid_paths()
    if unknown:
        raise ValueError(f"未知因子路径：{min(unknown)}")

    rows: list[dict[str, Any]] = []
    total = 0
    with closing(_connect(root)) as db:
        if target == "samples":
            sql = "SELECT batch_id, factor_paths, agent_pos, gt_pos FROM samples"
            params: tuple[str, ...] = (batch_id,) if batch_id else ()
            if batch_id:
                sql += " WHERE batch_id=?"
            for bid, paths, agent_pos, gt_pos in db.execute(sql + " ORDER BY rowid DESC", params):
                if not matches(json.loads(paths), all_of, any_of, exclude):
                    continue
                total += 1
                if total <= offset or (limit is not None and len(rows) >= limit):
                    continue
                rows.append(_read_sample_pair(root, bid, agent_pos, gt_pos))
        elif target == "cases":
            sql = (
                "SELECT c.batch_id, c.factor_paths, c.case_idx, s.agent_pos, s.gt_pos "
                "FROM eval_cases c JOIN samples s ON c.sample_fp = s.fingerprint"
            )
            params = (batch_id,) if batch_id else ()
            if batch_id:
                sql += " WHERE c.batch_id=?"
            for bid, paths, c_idx, a_pos, g_pos in db.execute(
                sql + " ORDER BY c.rowid DESC", params
            ):
                if not matches(json.loads(paths), all_of, any_of, exclude):
                    continue
                total += 1
                if total <= offset or (limit is not None and len(rows) >= limit):
                    continue
                pair = _read_sample_pair(root, bid, a_pos, g_pos)
                gt_case = pair["eval_gt"]["stage_b_eval_cases"][c_idx]
                rows.append(
                    {
                        "case_id": gt_case["case_id"],
                        "sample_id": pair["sample_id"],
                        "batch_id": bid,
                        "task_id": gt_case["task_id"],
                        "task_title": gt_case.get("task_title", gt_case["task_id"]),
                        "input_modality": gt_case.get("input_modality", "natural_language"),
                        "user_turn1": gt_case["user_turn1"],
                        "follow_up_turns": gt_case.get("follow_up_turns", []),
                        "factor_paths": json.loads(paths),
                        "expected_gt": gt_case.get("expected_gt", {}),
                        "history_events": pair["agent_view"]["stage_a_events"],
                    }
                )
        else:
            sql = (
                "SELECT e.batch_id, e.factor_paths, e.event_idx, s.agent_pos, s.gt_pos "
                "FROM history_events e JOIN samples s ON e.sample_fp = s.fingerprint"
            )
            params = (batch_id,) if batch_id else ()
            if batch_id:
                sql += " WHERE e.batch_id=?"
            for bid, paths, e_idx, a_pos, g_pos in db.execute(
                sql + " ORDER BY e.rowid DESC", params
            ):
                if not matches(json.loads(paths), all_of, any_of, exclude):
                    continue
                total += 1
                if total <= offset or (limit is not None and len(rows) >= limit):
                    continue
                pair = _read_sample_pair(root, bid, a_pos, g_pos)
                gt_ev = pair["eval_gt"]["stage_a_events"][e_idx]
                rows.append(
                    {
                        "node_id": gt_ev["node_id"],
                        "sample_id": pair["sample_id"],
                        "batch_id": bid,
                        "event_role": gt_ev.get("event_role", ""),
                        "timestamp": gt_ev.get("timestamp", ""),
                        "carrier": gt_ev.get("carrier", "dialogue"),
                        "input_modality": gt_ev.get("input_modality", "natural_language"),
                        "dialogue_turns": gt_ev.get("dialogue_turns", []),
                        "ticket": gt_ev.get("ticket_payload"),
                        "structured_label": gt_ev.get("structured_label", {}),
                        "factor_paths": json.loads(paths),
                    }
                )
    return {"total": total, "target": target, "rows": rows}


def _line(row: dict[str, Any]) -> bytes:
    return (json.dumps(row, ensure_ascii=False) + "\n").encode()


def export(rows: list[dict[str, Any]], fmt: str, target: str = "samples") -> bytes:
    if fmt == "jsonl":
        return b"".join(map(_line, rows))
    if fmt != "xlsx":
        raise ValueError("仅支持 jsonl / xlsx")
    book = Workbook(write_only=True)
    sheet = book.create_sheet("评测集" if target != "events" else "历史事件训练集")
    if target == "events":
        sheet.append(
            [
                "node_id",
                "sample_id",
                "carrier",
                "input_modality",
                "input_content",
                "structured_label",
                "factor_paths",
            ]
        )
        for row in rows:
            inp = (
                json.dumps(row["ticket"], ensure_ascii=False)
                if row.get("carrier") == "ticket" and row.get("ticket")
                else json.dumps(row.get("dialogue_turns", []), ensure_ascii=False)
            )
            sheet.append(
                [
                    row["node_id"],
                    row["sample_id"],
                    row["carrier"],
                    row["input_modality"],
                    inp,
                    json.dumps(row["structured_label"], ensure_ascii=False),
                    "\n".join(row["factor_paths"]),
                ]
            )
    elif target == "cases":
        sheet.append(
            [
                "case_id",
                "sample_id",
                "task_id",
                "input_modality",
                "user_turn1",
                "expected_gt",
                "factor_paths",
            ]
        )
        for row in rows:
            sheet.append(
                [
                    row["case_id"],
                    row["sample_id"],
                    row["task_id"],
                    row["input_modality"],
                    row["user_turn1"],
                    json.dumps(row["expected_gt"], ensure_ascii=False),
                    "\n".join(row["factor_paths"]),
                ]
            )
    else:
        sheet.append(["sample_id", "agent_view", "eval_gt", "factor_paths"])
        for row in rows:
            gt = row["eval_gt"]
            sheet.append(
                [
                    row["sample_id"],
                    json.dumps(row["agent_view"], ensure_ascii=False),
                    json.dumps(gt, ensure_ascii=False),
                    "\n".join(gt["factor_paths"]),
                ]
            )
    output = BytesIO()
    book.save(output)
    return output.getvalue()
