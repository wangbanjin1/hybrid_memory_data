"""Annotated FastAPI dependency injectors."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from src.web.db import AppDatabase
from src.web.services.edit_service import EditService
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


DbDep = Annotated[AppDatabase, Depends(get_db)]
ParadigmSvcDep = Annotated[ParadigmService, Depends(get_paradigm_service)]
RunSvcDep = Annotated[RunService, Depends(get_run_service)]
EditSvcDep = Annotated[EditService, Depends(get_edit_service)]
JobSvcDep = Annotated[JobService, Depends(get_job_service)]
