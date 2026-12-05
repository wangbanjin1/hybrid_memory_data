"""Thread-safe parameterized SQLite persistence layer for runs, QA reviews, edits, and jobs."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS run_meta (
    run_id TEXT PRIMARY KEY,
    paradigm_id TEXT NOT NULL DEFAULT 'network_assurance',
    release_status TEXT NOT NULL DEFAULT 'Draft',
    release_tag TEXT NOT NULL DEFAULT '',
    release_notes TEXT NOT NULL DEFAULT '',
    owner TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS qa_reviews (
    run_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '',
    taxonomy TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    reviewer TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (run_id, case_id)
);

CREATE TABLE IF NOT EXISTS case_edits (
    edit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    target_type TEXT NOT NULL,
    persona_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    editor TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    before_json TEXT NOT NULL,
    after_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_case_edits_run_target
ON case_edits (run_id, target_type, target_id, edit_id DESC);

CREATE TABLE IF NOT EXISTS generation_jobs (
    job_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    paradigm_id TEXT NOT NULL,
    preset_id TEXT NOT NULL,
    dry_run INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL,
    params_json TEXT NOT NULL,
    logs_json TEXT NOT NULL DEFAULT '[]',
    summary_json TEXT NOT NULL DEFAULT '{}',
    error_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class AppDatabase:
    """Lightweight SQLite manager using parameterized queries and WAL mode."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def ensure_run_meta(self, run_id: str, paradigm_id: str = "network_assurance", created_at: str = "") -> dict[str, Any]:
        now = created_at or utc_now_iso()
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM run_meta WHERE run_id = ?", (run_id,)).fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO run_meta (run_id, paradigm_id, release_status, release_tag, release_notes, owner, created_at, updated_at)
                    VALUES (?, ?, 'Draft', '', '', '', ?, ?)
                    """,
                    (run_id, paradigm_id, now, now),
                )
                row = conn.execute("SELECT * FROM run_meta WHERE run_id = ?", (run_id,)).fetchone()
            return dict(row)

    def get_all_run_meta(self) -> dict[str, dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM run_meta").fetchall()
            return {r["run_id"]: dict(r) for r in rows}

    def update_run_release(
        self,
        run_id: str,
        release_status: str,
        release_tag: str,
        release_notes: str,
        owner: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        self.ensure_run_meta(run_id)
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE run_meta
                SET release_status = ?, release_tag = ?, release_notes = ?, owner = ?, updated_at = ?
                WHERE run_id = ?
                """,
                (release_status, release_tag, release_notes, owner, now, run_id),
            )
            row = conn.execute("SELECT * FROM run_meta WHERE run_id = ?", (run_id,)).fetchone()
            return dict(row)

    def get_reviews_for_run(self, run_id: str) -> dict[str, dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM qa_reviews WHERE run_id = ?", (run_id,)).fetchall()
            return {r["case_id"]: dict(r) for r in rows}

    def get_review_counts_by_run(self) -> dict[str, dict[str, int]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id,
                       SUM(CASE WHEN status IN ('ok', 'issue') THEN 1 ELSE 0 END) AS reviewed,
                       SUM(CASE WHEN status = 'ok' THEN 1 ELSE 0 END) AS passed,
                       SUM(CASE WHEN status = 'issue' THEN 1 ELSE 0 END) AS issues
                FROM qa_reviews
                GROUP BY run_id
                """
            ).fetchall()
            return {
                r["run_id"]: {
                    "reviewed": int(r["reviewed"] or 0),
                    "passed": int(r["passed"] or 0),
                    "issues": int(r["issues"] or 0),
                }
                for r in rows
            }

    def upsert_review(
        self,
        run_id: str,
        case_id: str,
        status: str,
        taxonomy: str,
        note: str,
        reviewer: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO qa_reviews (run_id, case_id, status, taxonomy, note, reviewer, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, case_id) DO UPDATE SET
                    status = excluded.status,
                    taxonomy = excluded.taxonomy,
                    note = excluded.note,
                    reviewer = excluded.reviewer,
                    updated_at = excluded.updated_at
                """,
                (run_id, case_id, status, taxonomy, note, reviewer, now),
            )
            row = conn.execute(
                "SELECT * FROM qa_reviews WHERE run_id = ? AND case_id = ?",
                (run_id, case_id),
            ).fetchone()
            return dict(row)

    def record_edit(
        self,
        run_id: str,
        target_type: str,
        persona_id: str,
        target_id: str,
        editor: str,
        reason: str,
        before_obj: dict[str, Any],
        after_obj: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO case_edits (run_id, target_type, persona_id, target_id, editor, reason, before_json, after_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    target_type,
                    persona_id,
                    target_id,
                    editor,
                    reason,
                    json.dumps(before_obj, ensure_ascii=False),
                    json.dumps(after_obj, ensure_ascii=False),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM case_edits WHERE edit_id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def list_edits(
        self,
        run_id: str,
        target_type: str | None = None,
        target_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses = ["run_id = ?"]
        params: list[Any] = [run_id]
        if target_type:
            clauses.append("target_type = ?")
            params.append(target_type)
        if target_id:
            clauses.append("target_id = ?")
            params.append(target_id)
        params.append(max(1, min(limit, 200)))
        sql = f"SELECT * FROM case_edits WHERE {' AND '.join(clauses)} ORDER BY edit_id DESC LIMIT ?"
        with self.connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d["before"] = json.loads(d.pop("before_json"))
                d["after"] = json.loads(d.pop("after_json"))
                out.append(d)
            return out

    def get_edit_by_id(self, edit_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM case_edits WHERE edit_id = ?", (edit_id,)).fetchone()
            if row is None:
                return None
            d = dict(row)
            d["before"] = json.loads(d.pop("before_json"))
            d["after"] = json.loads(d.pop("after_json"))
            return d

    def create_job(
        self,
        job_id: str,
        run_id: str,
        paradigm_id: str,
        preset_id: str,
        dry_run: bool,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO generation_jobs
                    (job_id, run_id, paradigm_id, preset_id, dry_run, status, params_json, logs_json, summary_json, error_message, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'queued', ?, '[]', '{}', '', ?, ?)
                """,
                (job_id, run_id, paradigm_id, preset_id, 1 if dry_run else 0, json.dumps(params, ensure_ascii=False), now, now),
            )
            return self.get_job(job_id)  # type: ignore[return-value]

    def update_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        logs: list[str] | None = None,
        summary: dict[str, Any] | None = None,
        error_message: str | None = None,
    ) -> None:
        now = utc_now_iso()
        sets = ["updated_at = ?"]
        params: list[Any] = [now]
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if logs is not None:
            sets.append("logs_json = ?")
            params.append(json.dumps(logs[-200:], ensure_ascii=False))
        if summary is not None:
            sets.append("summary_json = ?")
            params.append(json.dumps(summary, ensure_ascii=False))
        if error_message is not None:
            sets.append("error_message = ?")
            params.append(error_message)
        params.append(job_id)
        with self.connect() as conn:
            conn.execute(f"UPDATE generation_jobs SET {', '.join(sets)} WHERE job_id = ?", tuple(params))

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM generation_jobs WHERE job_id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            return self._decode_job(dict(row))

    def list_jobs(self, limit: int = 40) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM generation_jobs ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
            return [self._decode_job(dict(r)) for r in rows]

    @staticmethod
    def _decode_job(d: dict[str, Any]) -> dict[str, Any]:
        d["dry_run"] = bool(d["dry_run"])
        d["params"] = json.loads(d.pop("params_json"))
        d["logs"] = json.loads(d.pop("logs_json"))
        d["summary"] = json.loads(d.pop("summary_json"))
        return d
