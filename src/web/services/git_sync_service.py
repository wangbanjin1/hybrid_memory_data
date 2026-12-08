"""Git repository pull synchronization and GitHub Push Webhook verification."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import subprocess
import threading
from pathlib import Path
from typing import Any

from src.web.db import AppDatabase, utc_now_iso
from src.web.errors import ConflictError, ForbiddenError, ValidationAppError
from src.web.services.run_service import RunService
from src.web.settings import WebSettings

logger = logging.getLogger(__name__)
_LAST_SYNC_KV_KEY = "last_git_sync"


class GitSyncService:
    """Safely executes fast-forward `git pull` updates and refreshes RunService caches."""

    def __init__(self, settings: WebSettings, run_service: RunService, db: AppDatabase) -> None:
        self.settings = settings
        self.run_service = run_service
        self.db = db
        self._lock = threading.Lock()

    @property
    def webhook_configured(self) -> bool:
        return bool((self.settings.github_webhook_secret or "").strip())

    def verify_webhook_signature(self, raw_body: bytes, signature_256: str | None) -> None:
        secret = (self.settings.github_webhook_secret or "").strip()
        if not secret:
            raise ForbiddenError("服务器未配置 EVALBENCH_GITHUB_WEBHOOK_SECRET，已拒绝 Webhook 调用")
        sig = (signature_256 or "").strip()
        if not sig.startswith("sha256="):
            raise ForbiddenError("缺少或非法的 X-Hub-Signature-256 签名头")
        expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ForbiddenError("GitHub Webhook 签名校验失败")

    def _git(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-C", str(self.settings.repo_root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )

    def _head_info(self) -> tuple[str, str]:
        if not (self.settings.repo_root / ".git").exists():
            return "", ""
        head = self._git("rev-parse", "--short", "HEAD")
        branch = self._git("rev-parse", "--abbrev-ref", "HEAD")
        return (
            head.stdout.strip() if head.returncode == 0 else "",
            branch.stdout.strip() if branch.returncode == 0 else "",
        )

    def _scan_run_ids(self) -> set[str]:
        if not self.settings.runs_dir.exists():
            return set()
        return {mf.parent.name for mf in self.settings.runs_dir.glob("*/manifest.json")}

    def _dirty_runs_info(self, run_id: str = "") -> tuple[list[str], int]:
        if not (self.settings.repo_root / ".git").exists():
            return [], 0
        scope = f"runs/{run_id}" if run_id else "runs"
        proc = self._git("status", "--porcelain", "--", scope)
        if proc.returncode != 0 or not proc.stdout.strip():
            return [], 0
        dirty_runs: list[str] = []
        seen: set[str] = set()
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        for ln in lines:
            path_part = ln[3:].strip().strip('"')
            if " -> " in path_part:
                path_part = path_part.split(" -> ", 1)[-1].strip().strip('"')
            segs = path_part.replace("\\", "/").split("/")
            if len(segs) >= 2 and segs[0] == "runs" and segs[1] not in seen:
                seen.add(segs[1])
                dirty_runs.append(segs[1])
        return dirty_runs, len(lines)

    def _ahead_count(self) -> int:
        if not (self.settings.repo_root / ".git").exists():
            return 0
        proc = self._git("rev-list", "--count", "@{u}..HEAD")
        if proc.returncode == 0 and proc.stdout.strip().isdigit():
            return int(proc.stdout.strip())
        return 0

    def get_status(self, run_id: str = "") -> dict[str, Any]:
        head_commit, branch = self._head_info()
        raw_last = self.db.get_kv(_LAST_SYNC_KV_KEY)
        last_sync = json.loads(raw_last) if raw_last else None
        dirty_runs, dirty_files = self._dirty_runs_info(run_id.strip())
        return {
            "git_available": (self.settings.repo_root / ".git").exists(),
            "branch": branch,
            "target_branch": self.settings.git_sync_branch or branch,
            "head_commit": head_commit,
            "webhook_configured": self.webhook_configured,
            "dirty_runs": dirty_runs,
            "dirty_files_count": dirty_files,
            "ahead_count": self._ahead_count(),
            "last_sync": last_sync,
        }

    def push_edits(self, *, run_id: str = "", message: str = "", editor: str = "") -> dict[str, Any]:
        """Stage and commit edits strictly inside runs/ (or runs/<run_id>/), then push to origin."""
        if not (self.settings.repo_root / ".git").exists():
            raise ValidationAppError("当前工作目录不是 Git 仓库，无法推送修改")
        rid = run_id.strip()
        if rid and ("/" in rid or "\\" in rid or ".." in rid):
            raise ValidationAppError("非法的批次 ID")
        scope = f"runs/{rid}" if rid else "runs"

        with self._lock:
            before_commit, cur_branch = self._head_info()
            target_branch = self.settings.git_sync_branch or cur_branch
            dirty_runs, _ = self._dirty_runs_info(rid)
            committed = False
            commit_msg = ""

            if dirty_runs:
                add_proc = self._git("add", "--", scope)
                if add_proc.returncode != 0:
                    raise ConflictError(f"暂存修订文件失败：{add_proc.stderr.strip() or add_proc.stdout.strip()}")

                diff_proc = self._git("diff", "--cached", "--name-only", "--", scope)
                staged_files = [ln.strip() for ln in diff_proc.stdout.splitlines() if ln.strip()]
                if staged_files:
                    commit_msg = message.strip() or self._build_edit_commit_message(rid, dirty_runs, editor)
                    c_proc = self._git("commit", "--only", "-m", commit_msg, "--", scope)
                    c_out = "\n".join(x for x in (c_proc.stdout.strip(), c_proc.stderr.strip()) if x).strip()
                    if c_proc.returncode != 0:
                        raise ConflictError(f"提交数据修订失败：{c_out or 'unknown error'}")
                    committed = True

            ahead = self._ahead_count()
            if not committed and ahead == 0:
                return {
                    "ok": True,
                    "committed": False,
                    "pushed": False,
                    "branch": target_branch,
                    "head_commit": before_commit,
                    "dirty_runs": [],
                    "commit_message": "",
                    "output": "当前没有待推送的样本修订或本地提交。",
                    "pushed_at": utc_now_iso(),
                }

            push_args = ["push", "origin", f"HEAD:{target_branch}"] if target_branch else ["push"]
            p_proc = self._git(*push_args)
            p_out = "\n".join(x for x in (p_proc.stdout.strip(), p_proc.stderr.strip()) if x).strip()
            if p_proc.returncode != 0:
                logger.warning("git push edits failed: %s", p_out)
                raise ConflictError(
                    f"推送远程仓库失败（若远端有更新提交，请先执行「拉取仓库更新」合并后再试）：{p_out or 'unknown error'}"
                )

            after_commit, after_branch = self._head_info()
            logger.info("Git push edits (%s): %s -> %s, committed=%s", scope, before_commit, after_commit, committed)
            return {
                "ok": True,
                "committed": committed,
                "pushed": True,
                "branch": after_branch or target_branch,
                "head_commit": after_commit,
                "dirty_runs": dirty_runs,
                "commit_message": commit_msg,
                "output": p_out or f"已推送至 origin/{after_branch or target_branch}",
                "pushed_at": utc_now_iso(),
            }

    def _build_edit_commit_message(self, run_id: str, dirty_runs: list[str], editor: str) -> str:
        target_label = run_id or (", ".join(dirty_runs[:3]) + ("..." if len(dirty_runs) > 3 else ""))
        edits = self.db.list_edits(run_id, limit=20) if run_id else []
        cids = list(dict.fromkeys(str(e["target_id"]) for e in edits))[:8]
        by_who = f" by {editor.strip()}" if editor.strip() else ""
        summary = f"data({target_label}): apply manual QA edits{by_who}"
        if not cids:
            return summary
        return f"{summary}\n\nEdited cases: {', '.join(cids)}"

    def pull_latest(self, *, trigger: str = "manual") -> dict[str, Any]:
        if not (self.settings.repo_root / ".git").exists():
            raise ValidationAppError("当前工作目录不是 Git 仓库，无法执行 git pull")

        with self._lock:
            before_commit, branch = self._head_info()
            before_runs = self._scan_run_ids()

            pull_args = ["pull", "--ff-only"]
            if self.settings.git_sync_branch:
                pull_args.extend(["origin", self.settings.git_sync_branch])

            proc = self._git(*pull_args)
            combined_out = "\n".join(x for x in (proc.stdout.strip(), proc.stderr.strip()) if x).strip()
            if proc.returncode != 0:
                logger.warning("git pull failed (trigger=%s): %s", trigger, combined_out)
                raise ConflictError(f"git pull --ff-only 失败，请检查工作区状态或远程连接：{combined_out or 'unknown error'}")

            after_commit, after_branch = self._head_info()
            frontend_changed = False
            if before_commit and after_commit and before_commit != after_commit:
                diff = self._git("diff", "--name-only", before_commit, after_commit, "--", "frontend/src")
                frontend_changed = bool(diff.stdout.strip())

            self.run_service.invalidate()
            synced = self.run_service.sync_all_runs()
            after_runs = self._scan_run_ids()
            added_runs = sorted(after_runs - before_runs)
            already_up_to_date = before_commit == after_commit and not added_runs

            summary = {
                "ok": True,
                "trigger": trigger,
                "already_up_to_date": already_up_to_date,
                "before_commit": before_commit,
                "head_commit": after_commit,
                "branch": after_branch or branch,
                "added_runs": added_runs,
                "total_runs": len(synced),
                "frontend_changed": frontend_changed,
                "output": combined_out or "Already up to date.",
                "synced_at": utc_now_iso(),
            }
            self.db.set_kv(_LAST_SYNC_KV_KEY, json.dumps(summary, ensure_ascii=False))
            logger.info(
                "Git sync (%s): %s -> %s, added_runs=%s",
                trigger,
                before_commit,
                after_commit,
                added_runs,
            )
            return summary
