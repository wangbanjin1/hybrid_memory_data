"""Employee ID login, admin unlock session, and reviewer attribution endpoints."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Query

from src.web.deps import AdminAuthDep, DbDep, GitHubSvcDep, IsAdminDep
from src.web.errors import ForbiddenError, ValidationAppError
from src.web.schemas import AdminLoginRequest, EmployeeLoginRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])

_VALID_EMP_RE = re.compile(r"^[A-Za-z0-9_-]{2,40}$")


@router.get("/session")
def get_session_capabilities(
    admin_auth: AdminAuthDep,
    is_admin: IsAdminDep,
    github_svc: GitHubSvcDep,
) -> dict[str, Any]:
    return {
        "admin_required": admin_auth.admin_required,
        "is_admin": is_admin,
        "github": github_svc.status_payload(),
        "public_base_url": admin_auth.settings.public_base_url,
    }


@router.post("/admin-login")
def admin_login(body: AdminLoginRequest, admin_auth: AdminAuthDep, db: DbDep) -> dict[str, Any]:
    token = admin_auth.verify_password(body.password, body.username)
    admin_uid = admin_auth.settings.admin_username
    user = db.login_reviewer(admin_uid, "管理员")
    return {
        "admin_token": token,
        "is_admin": True,
        "admin_required": admin_auth.admin_required,
        "user": user,
    }


@router.post("/login")
def login_employee(body: EmployeeLoginRequest, admin_auth: AdminAuthDep, db: DbDep) -> dict[str, Any]:
    eid = re.sub(r"\s+", "", body.employee_id or "").strip()
    if not _VALID_EMP_RE.match(eid):
        raise ValidationAppError("工号格式不正确：请输入 2–40 位字母、数字或下划线（如 w00123456）")
    if eid.lower() == admin_auth.settings.admin_username.lower():
        raise ForbiddenError(f"{admin_auth.settings.admin_username} 为管理员保留账号，请使用管理员密码登录")
    user = db.login_reviewer(eid, body.display_name)
    return {"user": user}


@router.get("/reviewers")
def list_reviewers(db: DbDep, run_id: str = Query(default="")) -> dict[str, Any]:
    return {"items": db.list_reviewers(run_id.strip() or None)}
