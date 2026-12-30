"""FastAPI application factory with lifespan initialization, request-ID logging, and SPA hosting."""

from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.pipeline.logging_setup import configure_logging
from src.web.db import AppDatabase
from src.web.errors import register_exception_handlers
from src.web.github_store import GitHubIssueStore
from src.web.routers import auth, github, jobs, paradigms, qa, rolling, runs
from src.web.services.admin_auth import AdminAuthService
from src.web.services.edit_service import EditService
from src.web.services.git_sync_service import GitSyncService
from src.web.services.github_service import GitHubService
from src.web.services.job_service import JobService
from src.web.services.paradigm_service import ParadigmService
from src.web.services.run_service import RunService
from src.web.settings import WebSettings

logger = logging.getLogger(__name__)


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

    @app.get("/api/intent-training")
    def intent_training(batch: str = "network"):
        root = cfg.repo_root / "data" / "intent_training"
        if batch == "network":
            path = root / "network.json"
        elif re.fullmatch(r"batch_[0-9]{8}_[0-9]{6}", batch) and (root/batch/"manifest.json").is_file():
            path = root / batch / "network.json"
        else:
            raise HTTPException(404, "训练批次不存在")
        if not path.is_file():
            raise HTTPException(404, "尚未生成意图训练样本")
        return FileResponse(path, media_type="application/json", headers={"Cache-Control": "no-store"})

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
