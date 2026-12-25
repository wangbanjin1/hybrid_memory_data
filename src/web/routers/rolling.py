"""EvalBench rolling dataset API (dual-granularity: eval cases & history events)."""

from __future__ import annotations

import sqlite3
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from src.pipeline import rolling
from src.pipeline.rolling_value_metrics import (
    compute_incremental_value_metrics,
    render_value_report_html,
)
from src.web.deps import AdminGuardDep
from src.web.errors import ConflictError, ValidationAppError

router = APIRouter(prefix="/api/rolling", tags=["rolling"])


class Generation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    count: int = Field(default=10, ge=1, le=500)
    seed: int = 42
    mode: Literal["dry_run", "use_llm"] = "dry_run"
    max_cases: int = Field(default=4, ge=1, le=6)


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["cases", "events", "samples", "all"] = "samples"
    batch_id: str | None = None
    all_of: list[str] = Field(default_factory=list)
    any_of: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)
    label_filters: dict[str, Any] = Field(default_factory=dict)


def root(request: Request):
    return request.app.state.settings.runs_dir / "rolling"


@router.get("/tree")
def tree():
    return rolling.tree_nodes()


@router.get("/batches")
def batches(request: Request):
    return rolling.batches(root(request))


@router.get("/tag-facets")
def tag_facets(request: Request, batch_id: str | None = None):
    return rolling.tag_facets(root(request), batch_id=batch_id)


@router.get("/value-metrics")
def value_metrics(request: Request, mode: Literal["dry_run", "use_llm"] | None = None):
    return compute_incremental_value_metrics(root(request), mode=mode)


@router.get("/value-report")
def value_report(request: Request, mode: Literal["dry_run", "use_llm"] | None = None):
    metrics = compute_incremental_value_metrics(root(request), mode=mode)
    return Response(
        render_value_report_html(metrics),
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="incremental_value_report.html"'},
    )


@router.post("/batches")
def generate(request: Request, body: Generation, admin: AdminGuardDep):
    try:
        return rolling.generate(root(request), **body.model_dump())
    except ValueError as exc:
        raise ValidationAppError(str(exc)) from exc
    except sqlite3.OperationalError as exc:
        if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
            raise ConflictError("已有批次正在生成，请稍后再试") from exc
        raise


def _select(request: Request, body: Selection, **page):
    try:
        return rolling.select(root(request), **body.model_dump(), **page)
    except ValueError as exc:
        raise ValidationAppError(str(exc)) from exc


@router.post("/search")
def search(request: Request, body: Selection, offset: int = 0):
    return _select(request, body, offset=max(offset, 0), limit=20)


@router.post("/export/{fmt}")
def export(request: Request, body: Selection, fmt: Literal["jsonl", "xlsx"]):
    rows = _select(request, body)["rows"]
    mime = (
        "application/x-ndjson"
        if fmt == "jsonl"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    prefix = f"rolling_{body.target}"
    return Response(
        rolling.export(rows, fmt, target=body.target),
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{prefix}.{fmt}"',
        },
    )
