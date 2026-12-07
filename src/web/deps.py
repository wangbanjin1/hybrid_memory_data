"""Annotated FastAPI dependency injectors."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Request

from src.web.db import AppDatabase
from src.web.services.admin_auth import AdminAuthService
from src.web.services.edit_service import EditService
from src.web.services.git_sync_service import GitSyncService
from src.web.services.github_service import GitHubService
from src.web.services.job_service import JobService
from src.web.services.paradigm_service import ParadigmService
from src.web.services.run_service import RunService


def get_db(request: Request) -> AppDatabase:
    return request.app.state.db


def get_paradigm_service(request: Request) -> ParadigmService:
    return request.app.state.paradigm_service


def get_run_service(request: Request) -> RunService:
    return request.app.state.run_service


def get_edit_service(request: Request) -> EditService:
    return request.app.state.edit_service


def get_job_service(request: Request) -> JobService:
    return request.app.state.job_service


def get_admin_auth(request: Request) -> AdminAuthService:
    return request.app.state.admin_auth


def get_github_service(request: Request) -> GitHubService:
    return request.app.state.github_service


def get_git_sync_service(request: Request) -> GitSyncService:
    return request.app.state.git_sync_service


def get_is_admin(
    auth: Annotated[AdminAuthService, Depends(get_admin_auth)],
    x_admin_token: str | None = Header(default=None),
) -> bool:
    return auth.is_valid_token(x_admin_token)


def require_admin(
    auth: Annotated[AdminAuthService, Depends(get_admin_auth)],
    x_admin_token: str | None = Header(default=None),
) -> None:
    auth.require_admin(x_admin_token)


DbDep = Annotated[AppDatabase, Depends(get_db)]
ParadigmSvcDep = Annotated[ParadigmService, Depends(get_paradigm_service)]
RunSvcDep = Annotated[RunService, Depends(get_run_service)]
EditSvcDep = Annotated[EditService, Depends(get_edit_service)]
JobSvcDep = Annotated[JobService, Depends(get_job_service)]
AdminAuthDep = Annotated[AdminAuthService, Depends(get_admin_auth)]
GitHubSvcDep = Annotated[GitHubService, Depends(get_github_service)]
GitSyncSvcDep = Annotated[GitSyncService, Depends(get_git_sync_service)]
IsAdminDep = Annotated[bool, Depends(get_is_admin)]
AdminGuardDep = Annotated[None, Depends(require_admin)]
