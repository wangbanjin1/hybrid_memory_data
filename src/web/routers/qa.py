"""QA triage, persistent review, user 3-way lineage, dual-view editing, and rollback endpoints."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Query

from src.web.deps import AdminAuthDep, AdminGuardDep, DbDep, EditSvcDep, IsAdminDep, RunSvcDep
from src.web.schemas import (
    QaReviewUpsertRequest,
    QaReviewsClearRequest,
    RollbackRequest,
    StageADialogueEditRequest,
    StageBCaseEditRequest,
)

router = APIRouter(prefix="/api/runs/{run_id}", tags=["qa"])


@router.get("/triage")
def list_triage_cases(
    run_id: str,
    svc: RunSvcDep,
    severity: str = Query(default="all"),
    review_filter: str = Query(default="all"),
    modality: str = Query(default="all"),
    multi_only: bool = Query(default=False),
    e4_only: bool = Query(default=False),
    persona_id: str = Query(default=""),
    reviewer_id: str = Query(default=""),
    q: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    return svc.get_triage_cases(
        run_id,
        severity=severity,
        review_filter=review_filter,
        modality=modality,
        multi_only=multi_only,
        e4_only=e4_only,
        persona_id=persona_id,
        reviewer_id=reviewer_id,
        q=q,
        page=page,
        page_size=page_size,
    )


@router.get("/users/{persona_id}")
def get_user_detail(run_id: str, persona_id: str, svc: RunSvcDep) -> dict[str, Any]:
    return svc.get_user_detail(run_id, persona_id)


@router.put("/reviews/{case_id}")
def upsert_review(
    run_id: str,
    case_id: str,
    body: QaReviewUpsertRequest,
    svc: RunSvcDep,
    db: DbDep,
) -> dict[str, Any]:
    svc._load_run(run_id)
    review = db.upsert_review(
        run_id=run_id,
        case_id=case_id,
        status=body.status,
        taxonomy=body.taxonomy,
        note=body.note,
        reviewer=body.reviewer,
        reviewer_id=body.reviewer_id,
    )
    return {"review": review}


@router.get("/reviews/export")
def export_review_markdown(run_id: str, svc: RunSvcDep, db: DbDep) -> dict[str, Any]:
    svc._load_run(run_id)
    reviews = db.get_reviews_for_run(run_id)
    grouped: dict[str, list[str]] = defaultdict(list)
    items: list[dict[str, Any]] = []
    for cid, rev in sorted(reviews.items()):
        has_note = bool((rev.get("note") or "").strip())
        if rev["status"] == "issue" or has_note or rev["taxonomy"]:
            cat = rev["taxonomy"] or "未分类问题"
            who = f" ({rev['reviewer']})" if rev.get("reviewer") else ""
            grouped[cat].append(f"- `{cid}` [{rev['status'] or 'note'}]{who}: {rev['note'] or '标为问题'}")
            for ann in rev.get("annotations") or []:
                if ann.get("employee_id") and ann["employee_id"] != rev.get("reviewer_id") and (ann.get("note") or "").strip():
                    grouped[cat].append(f"  - 补充批注 ({ann['label']}): {ann['note']}")
            items.append({
                "case_id": cid,
                "status": rev.get("status", ""),
                "taxonomy": rev.get("taxonomy", ""),
                "note": rev.get("note", ""),
                "reviewer": rev.get("reviewer", ""),
                "reviewer_id": rev.get("reviewer_id", ""),
                "updated_at": rev.get("updated_at", ""),
                "annotations": rev.get("annotations") or [],
            })
    if not grouped:
        md = f"# 质检问题清单（{run_id}）\n\n当前暂无标记为问题或带批注的样本。\n"
    else:
        sections = [f"## {cat}（{len(lines)}）\n" + "\n".join(lines) for cat, lines in grouped.items()]
        md = f"# 质检问题清单（{run_id}）\n\n" + "\n\n".join(sections) + "\n"
    return {"run_id": run_id, "issue_count": len(items), "markdown": md, "items": items}


@router.post("/reviews/clear")
def clear_reviews(
    run_id: str,
    body: QaReviewsClearRequest,
    svc: RunSvcDep,
    db: DbDep,
    admin_auth: AdminAuthDep,
    is_admin: IsAdminDep,
) -> dict[str, Any]:
    svc._load_run(run_id)
    force_all = (not admin_auth.admin_required) or is_admin
    res = db.clear_reviews(
        run_id,
        case_ids=body.case_ids or None,
        reviewer_id=body.reviewer_id,
        force_all=force_all,
    )
    return {"run_id": run_id, **res}


@router.patch("/cases/{case_id}")
def edit_stage_b_case(
    run_id: str,
    case_id: str,
    body: StageBCaseEditRequest,
    edit_svc: EditSvcDep,
    _: AdminGuardDep,
) -> dict[str, Any]:
    return edit_svc.edit_stage_b_case(run_id, case_id, body)


@router.patch("/users/{persona_id}/stage-a/{node_id}")
def edit_stage_a_dialogue(
    run_id: str,
    persona_id: str,
    node_id: str,
    body: StageADialogueEditRequest,
    edit_svc: EditSvcDep,
    _: AdminGuardDep,
) -> dict[str, Any]:
    return edit_svc.edit_stage_a_dialogue(run_id, persona_id, node_id, body)


@router.get("/edits")
def list_edits(
    run_id: str,
    db: DbDep,
    svc: RunSvcDep,
    target_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    svc._load_run(run_id)
    return {"items": db.list_edits(run_id, target_id=target_id, limit=limit)}


@router.post("/edits/{edit_id}/rollback")
def rollback_edit(
    run_id: str,
    edit_id: int,
    body: RollbackRequest,
    edit_svc: EditSvcDep,
    _: AdminGuardDep,
) -> dict[str, Any]:
    return edit_svc.rollback_edit(run_id, edit_id, editor=body.editor, reason=body.reason)
