"""Thread-safe parameterized SQLite persistence layer for runs, QA reviews, edits, and jobs."""

from __future__ import annotations

import json
import re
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

CREATE TABLE IF NOT EXISTS reviewers (
    employee_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL DEFAULT '',
    login_count INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_login_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS qa_reviews (
    run_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '',
    taxonomy TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    reviewer TEXT NOT NULL DEFAULT '',
    reviewer_id TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (run_id, case_id)
);

CREATE TABLE IF NOT EXISTS qa_annotation_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    employee_id TEXT NOT NULL DEFAULT '',
    display_name TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT '',
    taxonomy TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    UNIQUE(run_id, case_id, employee_id)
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

CREATE TABLE IF NOT EXISTS app_kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS github_issues (
    issue_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    scope_type TEXT NOT NULL,
    scope_key TEXT NOT NULL,
    issue_number INTEGER NOT NULL,
    issue_url TEXT NOT NULL,
    issue_title TEXT NOT NULL,
    issue_state TEXT NOT NULL DEFAULT 'open',
    repo TEXT NOT NULL,
    created_by TEXT NOT NULL DEFAULT '',
    last_comment_by TEXT NOT NULL DEFAULT '',
    comment_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_synced_at TEXT NOT NULL DEFAULT '',
    UNIQUE(run_id, scope_type, scope_key)
);

CREATE TABLE IF NOT EXISTS github_issue_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_record_id INTEGER NOT NULL,
    run_id TEXT NOT NULL,
    scope_type TEXT NOT NULL,
    scope_key TEXT NOT NULL,
    action TEXT NOT NULL,
    reviewer_id TEXT NOT NULL DEFAULT '',
    reviewer_label TEXT NOT NULL DEFAULT '',
    taxonomy TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    linked_case_ids_json TEXT NOT NULL DEFAULT '[]',
    github_comment_url TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_gh_events_run_scope
ON github_issue_events (run_id, scope_type, scope_key, event_id DESC);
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
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(qa_reviews)").fetchall()}
            if "reviewer_id" not in cols:
                conn.execute("ALTER TABLE qa_reviews ADD COLUMN reviewer_id TEXT NOT NULL DEFAULT ''")

    @staticmethod
    def _extract_reviewer_id(reviewer: str, reviewer_id: str = "") -> str:
        rid = re.sub(r"\s+", "", reviewer_id or "").strip()
        if rid:
            return rid
        raw = (reviewer or "").strip()
        m = re.search(r"\(([^()]+)\)$", raw)
        if m:
            return m.group(1).strip()
        return raw

    def login_reviewer(self, employee_id: str, display_name: str = "") -> dict[str, Any]:
        eid = re.sub(r"\s+", "", employee_id or "").strip()
        dname = (display_name or "").strip()
        now = utc_now_iso()
        with self.connect() as conn:
            existing = conn.execute("SELECT * FROM reviewers WHERE employee_id = ?", (eid,)).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO reviewers (employee_id, display_name, login_count, created_at, last_login_at) VALUES (?, ?, 1, ?, ?)",
                    (eid, dname, now, now),
                )
            else:
                final_name = dname or str(existing["display_name"] or "")
                conn.execute(
                    "UPDATE reviewers SET display_name = ?, login_count = login_count + 1, last_login_at = ? WHERE employee_id = ?",
                    (final_name, now, eid),
                )
            row = dict(conn.execute("SELECT * FROM reviewers WHERE employee_id = ?", (eid,)).fetchone())
        row["label"] = f"{row['display_name']} ({row['employee_id']})" if row.get("display_name") else row["employee_id"]
        return row

    def list_reviewers(self, run_id: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM reviewers ORDER BY last_login_at DESC").fetchall()]
            if run_id:
                rev_stats = {
                    r["rid"]: dict(r)
                    for r in conn.execute(
                        """
                        SELECT COALESCE(NULLIF(reviewer_id, ''), reviewer) AS rid,
                               COUNT(*) AS total,
                               SUM(CASE WHEN status IN ('ok', 'issue') THEN 1 ELSE 0 END) AS reviewed,
                               SUM(CASE WHEN status = 'issue' THEN 1 ELSE 0 END) AS issues,
                               SUM(CASE WHEN TRIM(note) != '' THEN 1 ELSE 0 END) AS notes
                        FROM qa_reviews
                        WHERE run_id = ?
                        GROUP BY rid
                        """,
                        (run_id,),
                    ).fetchall()
                }
            else:
                rev_stats = {}
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for r in rows:
            eid = r["employee_id"]
            seen.add(eid)
            st = rev_stats.get(eid) or rev_stats.get(r["display_name"] or "", {})
            out.append({
                **r,
                "label": f"{r['display_name']} ({eid})" if r.get("display_name") else eid,
                "reviewed": int(st.get("reviewed", 0) or 0),
                "issues": int(st.get("issues", 0) or 0),
                "notes": int(st.get("notes", 0) or 0),
            })
        for rid_k, st in rev_stats.items():
            if rid_k and rid_k not in seen:
                out.append({
                    "employee_id": rid_k,
                    "display_name": "",
                    "label": rid_k,
                    "reviewed": int(st.get("reviewed", 0) or 0),
                    "issues": int(st.get("issues", 0) or 0),
                    "notes": int(st.get("notes", 0) or 0),
                })
        return out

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
            ann_rows = conn.execute(
                "SELECT * FROM qa_annotation_logs WHERE run_id = ? ORDER BY updated_at DESC",
                (run_id,),
            ).fetchall()
        anns_by_cid: dict[str, list[dict[str, Any]]] = {}
        for ar in ann_rows:
            ad = dict(ar)
            anns_by_cid.setdefault(ad["case_id"], []).append({
                "employee_id": ad["employee_id"],
                "display_name": ad["display_name"],
                "label": f"{ad['display_name']} ({ad['employee_id']})" if ad.get("display_name") else ad["employee_id"],
                "status": ad["status"],
                "taxonomy": ad["taxonomy"],
                "note": ad["note"],
                "updated_at": ad["updated_at"],
            })
        out: dict[str, dict[str, Any]] = {}
        for r in rows:
            d = dict(r)
            d["reviewer_id"] = d.get("reviewer_id") or self._extract_reviewer_id(d.get("reviewer", ""))
            d["annotations"] = anns_by_cid.get(d["case_id"], [])
            out[d["case_id"]] = d
        return out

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
        reviewer_id: str = "",
    ) -> dict[str, Any]:
        now = utc_now_iso()
        rid = self._extract_reviewer_id(reviewer, reviewer_id)
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO qa_reviews (run_id, case_id, status, taxonomy, note, reviewer, reviewer_id, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id, case_id) DO UPDATE SET
                    status = excluded.status,
                    taxonomy = excluded.taxonomy,
                    note = excluded.note,
                    reviewer = excluded.reviewer,
                    reviewer_id = excluded.reviewer_id,
                    updated_at = excluded.updated_at
                """,
                (run_id, case_id, status, taxonomy, note, reviewer, rid, now),
            )
            if rid and (status or taxonomy or note.strip()):
                rev_row = conn.execute("SELECT display_name FROM reviewers WHERE employee_id = ?", (rid,)).fetchone()
                dname = str(rev_row["display_name"]) if rev_row else ""
                conn.execute(
                    """
                    INSERT INTO qa_annotation_logs (run_id, case_id, employee_id, display_name, status, taxonomy, note, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(run_id, case_id, employee_id) DO UPDATE SET
                        display_name = CASE WHEN excluded.display_name != '' THEN excluded.display_name ELSE qa_annotation_logs.display_name END,
                        status = excluded.status,
                        taxonomy = excluded.taxonomy,
                        note = excluded.note,
                        updated_at = excluded.updated_at
                    """,
                    (run_id, case_id, rid, dname, status, taxonomy, note, now),
                )
            elif rid and not (status or taxonomy or note.strip()):
                conn.execute(
                    "DELETE FROM qa_annotation_logs WHERE run_id = ? AND case_id = ? AND employee_id = ?",
                    (run_id, case_id, rid),
                )
            row = dict(
                conn.execute("SELECT * FROM qa_reviews WHERE run_id = ? AND case_id = ?", (run_id, case_id)).fetchone()
            )
            ann_rows = conn.execute(
                "SELECT * FROM qa_annotation_logs WHERE run_id = ? AND case_id = ? ORDER BY updated_at DESC",
                (run_id, case_id),
            ).fetchall()
        row["annotations"] = [
            {
                "employee_id": ar["employee_id"],
                "display_name": ar["display_name"],
                "label": f"{ar['display_name']} ({ar['employee_id']})" if ar["display_name"] else ar["employee_id"],
                "status": ar["status"],
                "taxonomy": ar["taxonomy"],
                "note": ar["note"],
                "updated_at": ar["updated_at"],
            }
            for ar in ann_rows
        ]
        return row

    def clear_reviews(
        self,
        run_id: str,
        *,
        case_ids: list[str] | None = None,
        reviewer_id: str = "",
        force_all: bool = False,
    ) -> dict[str, int]:
        rid = self._extract_reviewer_id("", reviewer_id)
        now = utc_now_iso()
        cleared = 0
        skipped = 0
        with self.connect() as conn:
            if case_ids:
                targets = list(dict.fromkeys(c.strip() for c in case_ids if c and c.strip()))
            else:
                targets = [
                    str(r["case_id"])
                    for r in conn.execute("SELECT case_id FROM qa_reviews WHERE run_id = ?", (run_id,)).fetchall()
                ]
            for cid in targets:
                rev_row = conn.execute(
                    "SELECT * FROM qa_reviews WHERE run_id = ? AND case_id = ?",
                    (run_id, cid),
                ).fetchone()
                if force_all:
                    c1 = conn.execute("DELETE FROM qa_annotation_logs WHERE run_id = ? AND case_id = ?", (run_id, cid)).rowcount
                    c2 = conn.execute("DELETE FROM qa_reviews WHERE run_id = ? AND case_id = ?", (run_id, cid)).rowcount
                    if c1 or c2 or rev_row is not None:
                        cleared += 1
                    continue

                removed_mine = 0
                if rid:
                    removed_mine = conn.execute(
                        "DELETE FROM qa_annotation_logs WHERE run_id = ? AND case_id = ? AND employee_id = ?",
                        (run_id, cid, rid),
                    ).rowcount
                remaining = conn.execute(
                    "SELECT * FROM qa_annotation_logs WHERE run_id = ? AND case_id = ? ORDER BY updated_at DESC LIMIT 1",
                    (run_id, cid),
                ).fetchone()
                if remaining is not None:
                    rem_lbl = (
                        f"{remaining['display_name']} ({remaining['employee_id']})"
                        if remaining["display_name"]
                        else remaining["employee_id"]
                    )
                    conn.execute(
                        """
                        UPDATE qa_reviews
                        SET status = ?, taxonomy = ?, note = ?, reviewer = ?, reviewer_id = ?, updated_at = ?
                        WHERE run_id = ? AND case_id = ?
                        """,
                        (remaining["status"], remaining["taxonomy"], remaining["note"], rem_lbl, remaining["employee_id"], now, run_id, cid),
                    )
                    if removed_mine:
                        cleared += 1
                    else:
                        skipped += 1
                elif rev_row is not None:
                    owner_id = self._extract_reviewer_id(str(rev_row["reviewer"] or ""), str(rev_row["reviewer_id"] or ""))
                    if not owner_id or (rid and owner_id == rid):
                        conn.execute("DELETE FROM qa_reviews WHERE run_id = ? AND case_id = ?", (run_id, cid))
                        cleared += 1
                    else:
                        skipped += 1
        return {"cleared_count": cleared, "skipped_others_count": skipped}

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

    def get_kv(self, key: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute("SELECT value FROM app_kv WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else None

    def set_kv(self, key: str, value: str) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO app_kv (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, now),
            )
