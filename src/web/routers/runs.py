"""Dataset runs, comparison, release management, and ZIP download endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from src.pipeline.rolling_task_coverage import summarize_task_batches
from src.web.deps import AdminGuardDep, DbDep, RunSvcDep
from src.web.schemas import ReleaseUpdateRequest

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.get("")
def list_runs(svc: RunSvcDep) -> dict[str, Any]:
    return {"items": svc.list_runs(include_unreleased=True)}


@router.get("/compare")
def compare_runs(
    svc: RunSvcDep,
    run_a: str = Query(..., min_length=1),
    run_b: str = Query(..., min_length=1),
) -> dict[str, Any]:
    return svc.compare_runs(run_a, run_b)


@router.get("/task-coverage")
def bench_task_coverage(svc: RunSvcDep) -> dict[str, Any]:
    ids = [row["run_id"] for row in svc.list_runs(include_unreleased=True)]
    return summarize_task_batches((rid, rid, svc._load_run(rid).samples) for rid in ids)


@router.get("/{run_id}")
def get_run_overview(run_id: str, svc: RunSvcDep) -> dict[str, Any]:
    return svc.get_run_overview(run_id)


@router.patch("/{run_id}/release")
def update_run_release(
    run_id: str,
    body: ReleaseUpdateRequest,
    svc: RunSvcDep,
    db: DbDep,
    _: AdminGuardDep,
) -> dict[str, Any]:
    svc._load_run(run_id)
    meta = db.update_run_release(
        run_id=run_id,
        release_status=body.release_status,
        release_tag=body.release_tag,
        release_notes=body.release_notes,
        owner=body.owner,
    )
    return {"meta": meta}


@router.get("/{run_id}/download-info")
def get_run_download_info(
    run_id: str,
    svc: RunSvcDep,
    bundle: str = Query(default="agent_eval"),
) -> dict[str, Any]:
    art = svc.get_export_zip_artifact(run_id, bundle=bundle)
    return {
        "run_id": run_id,
        "bundle": art["bundle"],
        "filename": art["filename"],
        "sha256": art["sha256"],
        "size_bytes": art["size_bytes"],
        "release_status": art["release_status"],
        "release_tag": art["release_tag"],
        "release_notes": art["release_notes"],
        "download_path": f"/api/runs/{run_id}/download?bundle={art['bundle']}",
    }


@router.get("/{run_id}/download")
def download_run_bundle(
    run_id: str,
    svc: RunSvcDep,
    bundle: str = Query(default="agent_eval"),
) -> FileResponse:
    art = svc.get_export_zip_artifact(run_id, bundle=bundle)
    return FileResponse(
        path=art["path"],
        media_type="application/zip",
        filename=str(art["filename"]),
        headers={"X-SHA256": str(art["sha256"])},
    )
