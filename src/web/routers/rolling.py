"""EvalBench rolling dataset API (dual-granularity: eval cases & history events)."""

from __future__ import annotations

import logging
import sqlite3
import threading
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from src.pipeline import rolling
from src.pipeline.rolling_task_coverage import (
    _resolve_run_id_map,
    compute_cumulative_task_coverage,
)
from src.pipeline.rolling_value_metrics import (
    compute_incremental_value_metrics,
    render_value_report_html,
)
from src.web.deps import AdminGuardDep
from src.web.errors import ConflictError, ValidationAppError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/rolling", tags=["rolling"])

_CACHE_LOCK = threading.Lock()
_CACHE_SIG: tuple[Path, tuple[tuple[int, int], ...]] | None = None
_CACHE: dict[tuple[Any, ...], Any] = {}


def _ledger_sig(rolling_root: Path) -> tuple[Path, tuple[tuple[int, int], ...]]:
    # SQLite can commit into the WAL before checkpointing the main database.
    stamps = []
    for name in ("index.sqlite3", "index.sqlite3-wal", "ledger.sqlite", "rolling.db", "ledger.db"):
        try:
            st = (rolling_root / name).stat()
        except FileNotFoundError:
            stamps.append((0, 0))
        else:
            stamps.append((st.st_mtime_ns, st.st_size))
    return rolling_root.resolve(), tuple(stamps)


def _cached(rolling_root: Path, key: tuple[Any, ...], builder):
    global _CACHE_SIG
    sig = _ledger_sig(rolling_root)
    with _CACHE_LOCK:
        if _CACHE_SIG != sig:
            _CACHE.clear()
            _CACHE_SIG = sig
        if key in _CACHE:
            return _CACHE[key]
    val = builder()
    with _CACHE_LOCK:
        if _CACHE_SIG == sig:
            _CACHE[key] = val
    return val


def _build_tag_facets_payload(
    rolling_root: Path, runs_dir: Path, batch_id: str | None = None
) -> dict[str, Any]:
    res = rolling.tag_facets(rolling_root, batch_id=batch_id)
    cov = _cached(
        rolling_root,
        ("task_coverage", None),
        lambda: compute_cumulative_task_coverage(rolling_root, runs_dir, mode=None),
    )
    run_map = _resolve_run_id_map(runs_dir)
    res["batch_labels"] = (
        [run_map.get(batch_id, batch_id)] if batch_id else list(cov.get("batch_labels") or [])
    )
    res["total_batches"] = len(res["batch_labels"])
    return res


def warmup_rolling_cache(rolling_root: Path, runs_dir: Path) -> None:
    """Warm rolling analytics & tag-extraction caches in a background thread."""
    if not rolling_root.exists():
        return
    try:
        _cached(
            rolling_root,
            ("value_metrics", None),
            lambda: compute_incremental_value_metrics(rolling_root, mode=None),
        )
        _cached(
            rolling_root,
            ("task_coverage", None),
            lambda: compute_cumulative_task_coverage(rolling_root, runs_dir, mode=None),
        )
        _cached(
            rolling_root,
            ("tag_facets", None),
            lambda: _build_tag_facets_payload(rolling_root, runs_dir, batch_id=None),
        )
        _cached(
            rolling_root,
            ("default_search", "all", 0),
            lambda: rolling.select(rolling_root, target="all", offset=0, limit=20),
        )
        logger.info("Rolling analytics & tag-extraction caches warmed")
    except Exception as exc:
        logger.warning("Rolling cache warmup skipped: %s", exc)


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
    r_root = root(request)
    runs_dir = request.app.state.settings.runs_dir
    return _cached(
        r_root,
        ("tag_facets", batch_id),
        lambda: _build_tag_facets_payload(r_root, runs_dir, batch_id=batch_id),
    )


@router.get("/value-metrics")
def value_metrics(request: Request, mode: Literal["dry_run", "use_llm"] | None = None):
    r_root = root(request)
    return _cached(
        r_root,
        ("value_metrics", mode),
        lambda: compute_incremental_value_metrics(r_root, mode=mode),
    )


@router.get("/task-coverage")
def task_coverage(request: Request, mode: Literal["dry_run", "use_llm"] | None = None):
    r_root = root(request)
    runs_dir = request.app.state.settings.runs_dir
    return _cached(
        r_root,
        ("task_coverage", mode),
        lambda: compute_cumulative_task_coverage(r_root, runs_dir, mode=mode),
    )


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
    off = max(offset, 0)
    is_default = (
        body.batch_id is None
        and not body.all_of
        and not body.any_of
        and not body.exclude
        and not body.label_filters
    )
    if is_default:
        r_root = root(request)
        return _cached(
            r_root,
            ("default_search", body.target, off),
            lambda: _select(request, body, offset=off, limit=20),
        )
    return _select(request, body, offset=off, limit=20)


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
