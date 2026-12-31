"""FastAPI application factory with lifespan initialization, request-ID logging, and SPA hosting."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.pipeline.logging_setup import configure_logging
from src.web.db import AppDatabase
from src.web.errors import register_exception_handlers
from src.web.github_store import GitHubIssueStore
from src.web.routers import auth, github, jobs, paradigms, qa, rolling, runs
from src.web.services.admin_auth import AdminAuthService
from src.web.services.edit_service import EditService
from src.web.services.git_sync_service import GitSyncService
from src.web.services.github_service import GitHubService
from src.web.services.intent_training_store import IntentTrainingStore
from src.web.services.job_service import JobService
from src.web.services.paradigm_service import ParadigmService
from src.web.services.run_service import RunService
from src.web.settings import WebSettings

logger = logging.getLogger(__name__)


class TrainingExportRequest(BaseModel):
    batch: str = "network"
    ids: list[str] | None = None


def create_app(settings: WebSettings | None = None) -> FastAPI:
    cfg = settings or WebSettings.from_env()
    configure_logging("INFO")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = AppDatabase(cfg.db_path)
        gh_store = GitHubIssueStore(db)
        admin_auth = AdminAuthService(cfg, db)
        github_svc = GitHubService(cfg, gh_store)
        paradigm_svc = ParadigmService(cfg)
        run_svc = RunService(cfg, db)
        edit_svc = EditService(run_svc, db)
        job_svc = JobService(cfg, db, paradigm_svc, run_svc)
        git_sync_svc = GitSyncService(cfg, run_svc, db)

        app.state.settings = cfg
        app.state.db = db
        app.state.admin_auth = admin_auth
        app.state.github_service = github_svc
        app.state.paradigm_service = paradigm_svc
        app.state.run_service = run_svc
        app.state.edit_service = edit_svc
        app.state.job_service = job_svc
        app.state.git_sync_service = git_sync_svc

        synced = run_svc.sync_all_runs()
        logger.info("EvalBench Studio ready (db=%s, synced_runs=%d)", cfg.db_path, len(synced))
        threading.Thread(
            target=rolling.warmup_rolling_cache,
            args=(cfg.runs_dir / "rolling", cfg.runs_dir),
            daemon=True,
            name="rolling-cache-warmup",
        ).start()
        yield

    app = FastAPI(title="EvalBench Studio", version="1.0.0", lifespan=lifespan)

    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Request-Id", "X-Admin-Token"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        req_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex[:12]
        request.state.request_id = req_id
        t0 = time.perf_counter()
        response = await call_next(request)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        response.headers["X-Request-Id"] = req_id
        if request.url.path.startswith("/api/"):
            logger.info("[%s] %s %s -> %d (%.1fms)", req_id, request.method, request.url.path, response.status_code, ms)
        return response

    register_exception_handlers(app)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "evalbench-studio"}

    training_store = IntentTrainingStore(cfg.repo_root)

    def context_batch(batch: str):
        if not re.fullmatch(r"batch_\d{8}_\d{6}", batch):
            raise HTTPException(422, "路由对照批次编号无效")
        folder = cfg.repo_root / "data" / "routing_context" / batch
        try:
            meta = json.loads((folder / "manifest.json").read_bytes())
            content = (folder / "samples.jsonl").read_bytes()
        except FileNotFoundError:
            raise HTTPException(404, "路由对照批次尚未生成")
        if hashlib.sha256(content).hexdigest() != meta["samples_hash"]:
            raise HTTPException(409, "样本与批次清单不一致")
        return meta, [json.loads(line) for line in content.splitlines()]

    @app.get("/api/intent-training/context")
    def routing_context():
        configs = cfg.repo_root / "configs"
        config = configs / "routing_context.json"
        if not config.is_file():
            raise HTTPException(404, "尚未配置路由对照批次")
        batch = json.loads(config.read_bytes())["batch_id"]
        meta, rows = context_batch(batch)
        increment = configs / "routing_context_increment.json"
        if increment.is_file():
            next_id = json.loads(increment.read_bytes())["batch_id"]
            child, more = context_batch(next_id)
            if child["parent"] != batch or child["source_hash"] != meta["source_hash"]:
                raise HTTPException(409, "增量来源与原批次不一致")
            batch = next_id
            rows.extend(more)
        return JSONResponse({"batch": batch, "source_batch": meta["source_batch"],
                             "initial_count": meta["total"], "rows": rows},
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/intent-training")
    def intent_training(request: Request, batch: str = "network"):
        path = training_store.resolve_path(batch)
        if path is None:
            raise HTTPException(404, "训练批次不存在或尚未生成意图训练样本")
        stat = path.stat()
        etag = f'"{stat.st_size}-{stat.st_mtime_ns}"'
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers={"ETag": etag, "Cache-Control": "no-cache"})
        return FileResponse(
            path,
            media_type="application/json",
            headers={"ETag": etag, "Cache-Control": "no-cache"},
        )

    @app.get("/api/intent-training/index")
    def intent_training_index(request: Request, batch: str = "network"):
        cohort = training_store.get_cohort(batch)
        if cohort is None:
            raise HTTPException(404, "训练批次不存在或尚未生成意图训练样本")
        headers = {"ETag": cohort.etag, "Cache-Control": "no-cache", "Vary": "Accept-Encoding"}
        if request.headers.get("if-none-match") == cohort.etag:
            return Response(status_code=304, headers=headers)
        if "gzip" in (request.headers.get("accept-encoding") or "").lower():
            return Response(
                content=cohort.index_gzip,
                media_type="application/json",
                headers={**headers, "Content-Encoding": "gzip"},
            )
        return Response(content=cohort.index_json, media_type="application/json", headers=headers)

    @app.get("/api/intent-training/sample/{sample_id}")
    def intent_training_sample(request: Request, sample_id: str, batch: str = "network"):
        cohort = training_store.get_cohort(batch)
        if cohort is None:
            raise HTTPException(404, "训练批次不存在")
        sample = cohort.samples_by_id.get(sample_id)
        if sample is None:
            raise HTTPException(404, f"样本不存在: {sample_id}")
        headers = {"ETag": cohort.etag, "Cache-Control": "no-cache"}
        if request.headers.get("if-none-match") == cohort.etag:
            return Response(status_code=304, headers=headers)
        return JSONResponse(content=sample, headers=headers)

    @app.get("/api/intent-training/batches")
    def intent_training_batches():
        return {"items": training_store.list_batches()}

    @app.get("/api/intent-training/download")
    def intent_training_download(batch: str = "network", fmt: str = "jsonl"):
        folder = training_store.resolve_dir(batch)
        if folder is None:
            raise HTTPException(404, "训练批次不存在")
        cohort = training_store.get_cohort(batch)
        label = cohort.batch_id if cohort and cohort.batch_id else batch
        if fmt == "jsonl":
            fpath = folder / "network.jsonl"
            if not fpath.is_file():
                raise HTTPException(404, "未找到 JSONL 文件")
            return FileResponse(
                fpath,
                media_type="application/x-ndjson",
                filename=f"{label}.jsonl",
            )
        if fmt == "json":
            fpath = folder / "network.json"
            return FileResponse(
                fpath,
                media_type="application/json",
                filename=f"{label}.json",
            )
        if fmt == "zip":
            built = training_store.build_zip_bytes(batch)
            if built is None:
                raise HTTPException(404, "打包失败")
            zip_name, zip_bytes = built
            return Response(
                content=zip_bytes,
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{zip_name}"'},
            )
        raise HTTPException(400, "不支持的下载格式，仅支持 jsonl / json / zip")

    @app.post("/api/intent-training/export")
    def intent_training_export(payload: TrainingExportRequest):
        cohort = training_store.get_cohort(payload.batch)
        if cohort is None:
            raise HTTPException(404, "训练批次不存在")
        ids = payload.ids if payload.ids is not None else list(cohort.sample_order)
        lines = [
            json.dumps(cohort.samples_by_id[sid], ensure_ascii=False)
            for sid in ids
            if sid in cohort.samples_by_id
        ]
        body = ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
        return Response(content=body, media_type="application/x-ndjson")

    app.include_router(auth.router)
    app.include_router(github.router)
    app.include_router(paradigms.router)
    app.include_router(rolling.router)
    app.include_router(runs.router)
    app.include_router(qa.router)
    app.include_router(jobs.router)

    # Serve compiled React SPA in production if frontend/dist exists
    dist_dir: Path = cfg.frontend_dist_dir
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return {"error": {"code": "NOT_FOUND", "message": f"Unknown API route: /{full_path}"}}
        index_html = dist_dir / "index.html"
        if index_html.exists():
            return FileResponse(index_html)
        return {
            "service": "EvalBench Studio API",
            "hint": "前端尚未构建，请运行 cd frontend && npm run build，或开发模式运行 npm run dev。",
        }

    return app
