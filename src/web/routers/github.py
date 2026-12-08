"""GitHub Issue feedback and git repository pull synchronization endpoints."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Header, Request

from src.web.deps import AdminGuardDep, DbDep, GitHubSvcDep, GitSyncSvcDep, RunSvcDep
from src.web.errors import ValidationAppError
from src.web.schemas import GitHubIssueSubmitRequest, GitPushEditsRequest
from src.web.services.github_service import BATCH_SCOPE_KEY

router = APIRouter(tags=["github"])


@router.get("/api/github/status")
def github_status(github_svc: GitHubSvcDep) -> dict[str, Any]:
    return github_svc.status_payload()


@router.get("/api/github/sync-status")
def github_sync_status(
    git_sync: GitSyncSvcDep,
    _: AdminGuardDep,
    run_id: str = "",
) -> dict[str, Any]:
    return git_sync.get_status(run_id=run_id)


@router.post("/api/github/sync")
def trigger_git_pull(git_sync: GitSyncSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return git_sync.pull_latest(trigger="manual")


@router.post("/api/github/push")
def trigger_git_push(
    body: GitPushEditsRequest,
    git_sync: GitSyncSvcDep,
    _: AdminGuardDep,
) -> dict[str, Any]:
    return git_sync.push_edits(run_id=body.run_id, message=body.message, editor=body.editor)


@router.post("/api/github/webhook")
async def receive_github_webhook(
    request: Request,
    git_sync: GitSyncSvcDep,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str = Header(default="push"),
) -> dict[str, Any]:
    raw_body = await request.body()
    git_sync.verify_webhook_signature(raw_body, x_hub_signature_256)

    if x_github_event == "ping":
        return {"ok": True, "event": "ping", "pong": True}
    if x_github_event != "push":
        return {"ok": True, "event": x_github_event, "skipped": True, "reason": "仅监听 push 事件"}

    payload: dict[str, Any] = {}
    if raw_body:
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise ValidationAppError("Webhook JSON 解析失败") from exc

    target_branch = (git_sync.settings.git_sync_branch or "").strip()
    ref = str(payload.get("ref") or "")
    if target_branch and ref and ref != f"refs/heads/{target_branch}":
        return {"ok": True, "event": "push", "skipped": True, "reason": f"忽略非目标分支推送：{ref}"}

    return git_sync.pull_latest(trigger="webhook")


@router.get("/api/runs/{run_id}/github/issues")
def list_run_github_issues(
    run_id: str,
    run_svc: RunSvcDep,
    github_svc: GitHubSvcDep,
) -> dict[str, Any]:
    run_svc._load_run(run_id)
    return {"items": github_svc.store.list_issues_for_run(run_id)}


@router.post("/api/runs/{run_id}/github/issues")
def submit_github_issue(
    run_id: str,
    body: GitHubIssueSubmitRequest,
    request: Request,
    run_svc: RunSvcDep,
    github_svc: GitHubSvcDep,
    db: DbDep,
) -> dict[str, Any]:
    loaded = run_svc._load_run(run_id)
    meta = db.ensure_run_meta(run_id, created_at=loaded.manifest.get("created_at_utc", ""))
    reviews = db.get_reviews_for_run(run_id)
    reviewer_id = (body.reviewer_id or body.reviewer or "").strip()
    reviewer_label = (body.reviewer or reviewer_id).strip()
    base_url = str(request.base_url).rstrip("/")

    case_ctx: dict[str, Any] | None = None
    linked_cases: list[dict[str, Any]] = []
    if body.scope_type == "case":
        cid = body.case_id.strip()
        if not cid:
            raise ValidationAppError("单题反馈必须指定 case_id")
        case_ctx = next((c for c in loaded.case_records if c.get("case_id") == cid), None)
        if case_ctx is None:
            raise ValidationAppError(f"题号 {cid} 不存在于批次 {run_id}")
        scope_key = cid
    else:
        scope_key = BATCH_SCOPE_KEY
        seen: set[str] = set()
        for cid in body.linked_case_ids:
            clean_cid = cid.strip()
            if not clean_cid or clean_cid in seen:
                continue
            seen.add(clean_cid)
            rev = reviews.get(clean_cid, {})
            linked_cases.append({
                "case_id": clean_cid,
                "taxonomy": rev.get("taxonomy", ""),
                "note": rev.get("note", ""),
            })

    return github_svc.submit_feedback(
        run_meta=meta,
        run_summary=loaded.summary,
        scope_type=body.scope_type,
        scope_key=scope_key,
        reviewer_id=reviewer_id,
        reviewer_label=reviewer_label,
        taxonomy=body.taxonomy,
        note=body.note,
        exported_markdown=body.exported_markdown,
        base_url=base_url,
        case_ctx=case_ctx,
        linked_cases=linked_cases,
    )


@router.post("/api/runs/{run_id}/github/issues/{scope_type}/{scope_key}/sync")
def sync_github_issue(
    run_id: str,
    scope_type: str,
    scope_key: str,
    run_svc: RunSvcDep,
    github_svc: GitHubSvcDep,
) -> dict[str, Any]:
    if scope_type not in ("batch", "case"):
        raise ValidationAppError("scope_type 仅支持 batch 或 case")
    run_svc._load_run(run_id)
    updated = github_svc.sync_issue(run_id, scope_type, scope_key)
    return {"issue": updated}
