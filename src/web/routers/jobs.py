"""Background generation job and LLM default configuration endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from src.web.deps import AdminGuardDep, DbDep, JobSvcDep
from src.web.errors import NotFoundError
from src.web.schemas import LaunchJobRequest

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("/llm-defaults")
def get_llm_defaults(job_svc: JobSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return job_svc.get_llm_defaults()


@router.get("")
def list_jobs(db: DbDep, _: AdminGuardDep, limit: int = Query(default=40, ge=1, le=100)) -> dict[str, Any]:
    return {"items": db.list_jobs(limit=limit)}


@router.post("", status_code=202)
def launch_job(body: LaunchJobRequest, job_svc: JobSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return {"job": job_svc.launch(body)}


@router.get("/{job_id}")
def get_job(job_id: str, db: DbDep, _: AdminGuardDep) -> dict[str, Any]:
    job = db.get_job(job_id)
    if job is None:
        raise NotFoundError("生成任务", job_id)
    return {"job": job}
