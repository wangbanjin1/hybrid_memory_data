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

    def get_status(self) -> dict[str, Any]:
        head_commit, branch = self._head_info()
        raw_last = self.db.get_kv(_LAST_SYNC_KV_KEY)
        last_sync = json.loads(raw_last) if raw_last else None
        return {
            "git_available": (self.settings.repo_root / ".git").exists(),
            "branch": branch,
            "target_branch": self.settings.git_sync_branch or branch,
            "head_commit": head_commit,
            "webhook_configured": self.webhook_configured,
            "last_sync": last_sync,
        }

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
