"""Typed application settings for EvalBench Studio with optional .env loading."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from src.pipeline.config import REPO_ROOT


def _load_dotenv_file(env_path: Path) -> None:
    """Load simple KEY=VALUE lines from .env without overriding existing os.environ entries."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


@dataclass(frozen=True)
class WebSettings:
    repo_root: Path = REPO_ROOT
    runs_dir: Path = field(default_factory=lambda: REPO_ROOT / "runs")
    paradigms_dir: Path = field(default_factory=lambda: REPO_ROOT / "paradigms")
    dashboard_root: Path = field(default_factory=lambda: REPO_ROOT / ".lavish")
    db_path: Path = field(default_factory=lambda: REPO_ROOT / "data" / "app.db")
    cache_dir: Path = field(default_factory=lambda: REPO_ROOT / "data" / "cache")
    frontend_dist_dir: Path = field(default_factory=lambda: REPO_ROOT / "frontend" / "dist")
    admin_username: str = "admin"
    admin_password: str = ""
    admin_token_secret: str = ""
    github_token: str = ""
    github_repo: str = ""
    github_api_base: str = "https://api.github.com"
    github_webhook_secret: str = ""
    git_sync_branch: str = ""
    public_base_url: str = ""
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8001",
        "http://127.0.0.1:8001",
    )

    @classmethod
    def from_env(cls) -> "WebSettings":
        root = Path(os.environ.get("EVALBENCH_REPO_ROOT", str(REPO_ROOT))).resolve()
        _load_dotenv_file(root / ".env")
        db_raw = os.environ.get("EVALBENCH_DB_PATH")
        runs_raw = os.environ.get("EVALBENCH_RUNS_DIR")
        cache_raw = os.environ.get("EVALBENCH_CACHE_DIR")
        cors_raw = os.environ.get("EVALBENCH_CORS_ORIGINS")
        origins = tuple(x.strip() for x in cors_raw.split(",") if x.strip()) if cors_raw else cls.cors_origins
        return cls(
            repo_root=root,
            runs_dir=Path(runs_raw).resolve() if runs_raw else root / "runs",
            paradigms_dir=root / "paradigms",
            dashboard_root=root / ".lavish",
            db_path=Path(db_raw).resolve() if db_raw else root / "data" / "app.db",
            cache_dir=Path(cache_raw).resolve() if cache_raw else root / "data" / "cache",
            frontend_dist_dir=root / "frontend" / "dist",
            admin_username=(os.environ.get("EVALBENCH_ADMIN_USER", "admin").strip() or "admin"),
            admin_password=os.environ.get("EVALBENCH_ADMIN_PASSWORD", "").strip(),
            admin_token_secret=os.environ.get("EVALBENCH_ADMIN_SECRET", "").strip(),
            github_token=os.environ.get("EVALBENCH_GITHUB_TOKEN", "").strip(),
            github_repo=os.environ.get("EVALBENCH_GITHUB_REPO", "").strip(),
            github_api_base=(os.environ.get("EVALBENCH_GITHUB_API_BASE", "https://api.github.com").strip() or "https://api.github.com").rstrip("/"),
            github_webhook_secret=os.environ.get("EVALBENCH_GITHUB_WEBHOOK_SECRET", "").strip(),
            git_sync_branch=os.environ.get("EVALBENCH_GIT_BRANCH", "").strip(),
            public_base_url=os.environ.get("EVALBENCH_PUBLIC_BASE_URL", "").strip().rstrip("/"),
            cors_origins=origins,
        )
