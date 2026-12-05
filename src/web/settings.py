"""Typed application settings for EvalBench Studio."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from src.pipeline.config import REPO_ROOT


@dataclass(frozen=True)
class WebSettings:
    repo_root: Path = REPO_ROOT
    runs_dir: Path = field(default_factory=lambda: REPO_ROOT / "runs")
    paradigms_dir: Path = field(default_factory=lambda: REPO_ROOT / "paradigms")
    dashboard_root: Path = field(default_factory=lambda: REPO_ROOT / ".lavish")
    db_path: Path = field(default_factory=lambda: REPO_ROOT / "data" / "app.db")
    frontend_dist_dir: Path = field(default_factory=lambda: REPO_ROOT / "frontend" / "dist")
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    )

    @classmethod
    def from_env(cls) -> "WebSettings":
        root = Path(os.environ.get("EVALBENCH_REPO_ROOT", str(REPO_ROOT))).resolve()
        db_raw = os.environ.get("EVALBENCH_DB_PATH")
        runs_raw = os.environ.get("EVALBENCH_RUNS_DIR")
        cors_raw = os.environ.get("EVALBENCH_CORS_ORIGINS")
        origins = tuple(x.strip() for x in cors_raw.split(",") if x.strip()) if cors_raw else cls.cors_origins
        return cls(
            repo_root=root,
            runs_dir=Path(runs_raw).resolve() if runs_raw else root / "runs",
            paradigms_dir=root / "paradigms",
            dashboard_root=root / ".lavish",
            db_path=Path(db_raw).resolve() if db_raw else root / "data" / "app.db",
            frontend_dist_dir=root / "frontend" / "dist",
            cors_origins=origins,
        )
