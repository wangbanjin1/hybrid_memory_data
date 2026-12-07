"""SQLite persistence helpers for run/case GitHub Issue mappings and audit events."""

from __future__ import annotations

import json
from typing import Any

from src.web.db import AppDatabase, utc_now_iso


class GitHubIssueStore:
    """Manages persistent single-issue-per-scope mappings and comment/reopen history."""

    def __init__(self, db: AppDatabase) -> None:
        self.db = db

    def get_issue(self, run_id: str, scope_type: str, scope_key: str) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM github_issues WHERE run_id = ? AND scope_type = ? AND scope_key = ?",
                (run_id, scope_type, scope_key),
            ).fetchone()
            return dict(row) if row else None

    def list_issues_for_run(self, run_id: str) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM github_issues WHERE run_id = ? ORDER BY updated_at DESC, issue_id DESC",
                (run_id,),
            ).fetchall()
            ev_rows = conn.execute(
                "SELECT * FROM github_issue_events WHERE run_id = ? ORDER BY event_id DESC",
                (run_id,),
            ).fetchall()
        events_by_issue: dict[int, list[dict[str, Any]]] = {}
        for er in ev_rows:
            ed = dict(er)
            ed["linked_case_ids"] = json.loads(ed.pop("linked_case_ids_json") or "[]")
            events_by_issue.setdefault(int(ed["issue_record_id"]), []).append(ed)
        out: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["events"] = events_by_issue.get(int(item["issue_id"]), [])
            out.append(item)
        return out

    def create_issue_record(
        self,
        *,
        run_id: str,
        scope_type: str,
        scope_key: str,
        issue_number: int,
        issue_url: str,
        issue_title: str,
        issue_state: str,
        repo: str,
        created_by: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO github_issues
                    (run_id, scope_type, scope_key, issue_number, issue_url, issue_title, issue_state, repo, created_by, last_comment_by, comment_count, created_at, updated_at, last_synced_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                ON CONFLICT(run_id, scope_type, scope_key) DO UPDATE SET
                    issue_number = excluded.issue_number,
                    issue_url = excluded.issue_url,
                    issue_title = excluded.issue_title,
                    issue_state = excluded.issue_state,
                    repo = excluded.repo,
                    updated_at = excluded.updated_at,
                    last_synced_at = excluded.last_synced_at
                """,
                (run_id, scope_type, scope_key, issue_number, issue_url, issue_title, issue_state, repo, created_by, created_by, now, now, now),
            )
            row = conn.execute(
                "SELECT * FROM github_issues WHERE run_id = ? AND scope_type = ? AND scope_key = ?",
                (run_id, scope_type, scope_key),
            ).fetchone()
            return dict(row)

    def bump_comment(
        self,
        *,
        run_id: str,
        scope_type: str,
        scope_key: str,
        issue_state: str,
        comment_by: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.db.connect() as conn:
            conn.execute(
                """
                UPDATE github_issues
                SET issue_state = ?, last_comment_by = ?, comment_count = comment_count + 1, updated_at = ?, last_synced_at = ?
                WHERE run_id = ? AND scope_type = ? AND scope_key = ?
                """,
                (issue_state, comment_by, now, now, run_id, scope_type, scope_key),
            )
            row = conn.execute(
                "SELECT * FROM github_issues WHERE run_id = ? AND scope_type = ? AND scope_key = ?",
                (run_id, scope_type, scope_key),
            ).fetchone()
            return dict(row)

    def update_sync_state(
        self,
        *,
        run_id: str,
        scope_type: str,
        scope_key: str,
        issue_state: str,
        issue_title: str,
        issue_url: str,
    ) -> dict[str, Any] | None:
        now = utc_now_iso()
        with self.db.connect() as conn:
            conn.execute(
                """
                UPDATE github_issues
                SET issue_state = ?, issue_title = ?, issue_url = ?, last_synced_at = ?
                WHERE run_id = ? AND scope_type = ? AND scope_key = ?
                """,
                (issue_state, issue_title, issue_url, now, run_id, scope_type, scope_key),
            )
            row = conn.execute(
                "SELECT * FROM github_issues WHERE run_id = ? AND scope_type = ? AND scope_key = ?",
                (run_id, scope_type, scope_key),
            ).fetchone()
            return dict(row) if row else None

    def record_event(
        self,
        *,
        issue_record_id: int,
        run_id: str,
        scope_type: str,
        scope_key: str,
        action: str,
        reviewer_id: str,
        reviewer_label: str,
        taxonomy: str,
        note: str,
        linked_case_ids: list[str],
        github_comment_url: str,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self.db.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO github_issue_events
                    (issue_record_id, run_id, scope_type, scope_key, action, reviewer_id, reviewer_label, taxonomy, note, linked_case_ids_json, github_comment_url, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    issue_record_id,
                    run_id,
                    scope_type,
                    scope_key,
                    action,
                    reviewer_id,
                    reviewer_label,
                    taxonomy,
                    note,
                    json.dumps(linked_case_ids, ensure_ascii=False),
                    github_comment_url,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM github_issue_events WHERE event_id = ?", (cur.lastrowid,)).fetchone()
            ed = dict(row)
            ed["linked_case_ids"] = json.loads(ed.pop("linked_case_ids_json") or "[]")
            return ed
