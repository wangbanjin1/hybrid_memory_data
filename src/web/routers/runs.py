"""Dataset runs, comparison, release management, and ZIP download endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import Response

from src.web.deps import DbDep, RunSvcDep
from src.web.schemas import ReleaseUpdateRequest

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.get("")
def list_runs(svc: RunSvcDep) -> dict[str, Any]:
    return {"items": svc.list_runs()}


@router.get("/compare")
def compare_runs(
    svc: RunSvcDep,
    run_a: str = Query(..., min_length=1),
    run_b: str = Query(..., min_length=1),
) -> dict[str, Any]:
    return svc.compare_runs(run_a, run_b)


@router.get("/{run_id}")
def get_run_overview(run_id: str, svc: RunSvcDep) -> dict[str, Any]:
    return svc.get_run_overview(run_id)


@router.patch("/{run_id}/release")
def update_run_release(
    run_id: str,
    body: ReleaseUpdateRequest,
    svc: RunSvcDep,
    db: DbDep,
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


@router.get("/{run_id}/download")
def download_run_bundle(
    run_id: str,
    svc: RunSvcDep,
    bundle: str = Query(default="agent_eval"),
) -> Response:
    payload, filename = svc.build_export_zip(run_id, bundle=bundle)
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
