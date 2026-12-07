"""Stateless HMAC-signed admin session authentication for EvalBench Studio."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from src.web.db import AppDatabase
from src.web.errors import ForbiddenError, UnauthorizedError
from src.web.settings import WebSettings

TOKEN_TTL_SECONDS = 7 * 24 * 3600
_SECRET_KV_KEY = "admin_token_secret"


class AdminAuthService:
    """Issues and verifies HMAC-SHA256 admin tokens when EVALBENCH_ADMIN_PASSWORD is set."""

    def __init__(self, settings: WebSettings, db: AppDatabase) -> None:
        self.settings = settings
        self.db = db
        self._secret = self._resolve_secret()

    @property
    def admin_required(self) -> bool:
        return bool((self.settings.admin_password or "").strip())

    def _resolve_secret(self) -> bytes:
        configured = (self.settings.admin_token_secret or "").strip()
        if configured:
            return configured.encode("utf-8")
        stored = self.db.get_kv(_SECRET_KV_KEY)
        if not stored:
            stored = secrets.token_hex(32)
            self.db.set_kv(_SECRET_KV_KEY, stored)
        return stored.encode("utf-8")

    def verify_password(self, password: str, username: str = "") -> str:
        uname = (username or self.settings.admin_username).strip()
        if uname.lower() != self.settings.admin_username.lower():
            raise UnauthorizedError(f"管理员账号应为 {self.settings.admin_username}")
        if not self.admin_required:
            return self.issue_token()
        expected = self.settings.admin_password.encode("utf-8")
        provided = (password or "").encode("utf-8")
        if not hmac.compare_digest(provided, expected):
            raise UnauthorizedError("管理员密码不正确")
        return self.issue_token()

    def issue_token(self) -> str:
        payload = {"role": "admin", "exp": int(time.time()) + TOKEN_TTL_SECONDS, "nonce": secrets.token_hex(8)}
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        body = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
        sig = hmac.new(self._secret, body.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{body}.{sig}"

    def is_valid_token(self, token: str | None) -> bool:
        if not self.admin_required:
            return True
        raw_tok = (token or "").strip()
        if "." not in raw_tok:
            return False
        body, sig = raw_tok.split(".", 1)
        expected_sig = hmac.new(self._secret, body.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            return False
        try:
            padded = body + "=" * (-len(body) % 4)
            data: dict[str, Any] = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        except Exception:
            return False
        return data.get("role") == "admin" and int(data.get("exp", 0)) > int(time.time())

    def require_admin(self, token: str | None) -> None:
        if not self.is_valid_token(token):
            raise ForbiddenError("该操作仅限管理员，请先在左下角输入管理员密码解锁")
