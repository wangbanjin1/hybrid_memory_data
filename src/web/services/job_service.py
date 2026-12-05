"""Background pipeline job runner with custom runtime API endpoint/token support."""

from __future__ import annotations

import json
import logging
import os
import threading
import uuid
from datetime import datetime
from typing import Any

from src.pipeline.config import load_config
from src.pipeline.llm_client import load_dotenv_if_present
from src.pipeline.runner import run_pipeline
from src.web.db import AppDatabase
from src.web.errors import NotFoundError
from src.web.schemas import LaunchJobRequest
from src.web.services.paradigm_service import ParadigmService
from src.web.services.run_service import RunService
from src.web.settings import WebSettings

logger = logging.getLogger(__name__)


class _JobLogHandler(logging.Handler):
    def __init__(self, logs: list[str], on_flush) -> None:
        super().__init__(level=logging.INFO)
        self._logs = logs
        self._on_flush = on_flush
        self._fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s", "%H:%M:%S")

    def emit(self, record: logging.LogRecord) -> None:
        if not record.name.startswith("src.pipeline"):
            return
        self._logs.append(self._fmt.format(record))
        if len(self._logs) % 3 == 0:
            self._on_flush()


class JobService:
    """Schedules asynchronous dataset generation jobs using the existing src.pipeline runner."""

    def __init__(
        self,
        settings: WebSettings,
        db: AppDatabase,
        paradigm_service: ParadigmService,
        run_service: RunService,
    ) -> None:
        self.settings = settings
        self.db = db
        self.paradigm_service = paradigm_service
        self.run_service = run_service

    def get_llm_defaults(self) -> dict[str, Any]:
        load_dotenv_if_present()
        cfg = load_config()
        llm = cfg.get("llm") or {}
        key_env = llm.get("api_key_env", "DASHSCOPE_API_KEY")
        has_key = bool(os.environ.get(key_env, "").strip())
        return {
            "base_url": llm.get("base_url", ""),
            "generator_model": llm.get("generator_model", ""),
            "judge_model": llm.get("judge_model", ""),
            "embedding_model": llm.get("embedding_model", ""),
            "api_key_env": key_env,
            "has_default_key": has_key,
        }

    def launch(self, req: LaunchJobRequest) -> dict[str, Any]:
        paradigm = self.paradigm_service.get_paradigm_detail(req.paradigm_id)
        preset = next((p for p in paradigm["presets"] if p["id"] == req.preset_id), None)
        if not preset:
            raise NotFoundError("预设方案", req.preset_id)

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_id = req.run_id.strip() or f"{req.preset_id}_{'dryrun' if req.dry_run else 'real'}_{stamp}"
        job_id = f"job_{uuid.uuid4().hex[:10]}"

        overrides: list[str] = [
            f"paths.runs_dir={json.dumps(str(self.settings.runs_dir))}",
            f"paths.dashboard_root={json.dumps(str(self.settings.dashboard_root))}",
        ]
        if req.max_users is not None:
            overrides.append(f"dataset.max_users={req.max_users}")
        if req.semi_structured_ratio is not None:
            nl = round(1.0 - req.semi_structured_ratio, 4)
            overrides.append(f"ratios.input_modality_probs.natural_language={nl}")
            overrides.append(f"ratios.input_modality_probs.semi_structured_3gpp_opt1={req.semi_structured_ratio}")
        if req.seed is not None:
            overrides.append(f"seed={req.seed}")
        if req.llm_base_url.strip():
            overrides.append(f"llm.base_url={json.dumps(req.llm_base_url.strip())}")
        if req.llm_generator_model.strip():
            overrides.append(f"llm.generator_model={json.dumps(req.llm_generator_model.strip())}")
        if req.llm_judge_model.strip():
            overrides.append(f"llm.judge_model={json.dumps(req.llm_judge_model.strip())}")

        # Keep custom API token strictly in scoped runtime env var (never written to SQLite or config)
        custom_key = req.llm_api_key.strip()
        scoped_env_name = ""
        if custom_key and not req.dry_run:
            scoped_env_name = f"EVALBENCH_JOB_KEY_{job_id.upper()}"
            overrides.append(f"llm.api_key_env={json.dumps(scoped_env_name)}")

        job = self.db.create_job(
            job_id=job_id,
            run_id=run_id,
            paradigm_id=req.paradigm_id,
            preset_id=req.preset_id,
            dry_run=req.dry_run,
            params={
                "preset_path": preset["path"],
                "max_users": req.max_users,
                "semi_structured_ratio": req.semi_structured_ratio,
                "seed": req.seed,
                "custom_base_url": req.llm_base_url.strip() or "(默认接口)",
                "custom_api_key_provided": bool(custom_key),
                "generator_model": req.llm_generator_model.strip() or "(默认模型)",
                "judge_model": req.llm_judge_model.strip() or "(默认模型)",
            },
        )
        t = threading.Thread(
            target=self._run_worker,
            args=(job_id, run_id, req.paradigm_id, preset["path"], overrides, req.dry_run, scoped_env_name, custom_key),
            daemon=True,
        )
        t.start()
        return job

    def _run_worker(
        self,
        job_id: str,
        run_id: str,
        paradigm_id: str,
        preset_path: str,
        overrides: list[str],
        dry_run: bool,
        scoped_env_name: str,
        custom_key: str,
    ) -> None:
        logs: list[str] = [f"任务 {job_id} 已启动（批次={run_id}，模式={'离线模拟' if dry_run else '真实大模型'}）"]
        self.db.update_job(job_id, status="running", logs=logs)
        handler = _JobLogHandler(logs, lambda: self.db.update_job(job_id, logs=logs))
        root_logger = logging.getLogger("src.pipeline")
        root_logger.addHandler(handler)
        if scoped_env_name and custom_key:
            os.environ[scoped_env_name] = custom_key
        try:
            res = run_pipeline(
                preset_path=preset_path,
                cli_overrides=overrides,
                dry_run=dry_run,
                run_id=run_id,
            )
            self.db.ensure_run_meta(run_id, paradigm_id=paradigm_id)
            self.run_service.invalidate(run_id)
            logs.append(f"任务完成：{run_id}（全部通过={res['summary'].get('all_passed')}）")
            self.db.update_job(job_id, status="completed", logs=logs, summary=res["summary"])
        except Exception as exc:
            logger.exception("Generation job %s failed", job_id)
            logs.append(f"任务失败：{exc}")
            self.db.update_job(job_id, status="failed", logs=logs, error_message=str(exc))
        finally:
            if scoped_env_name:
                os.environ.pop(scoped_env_name, None)
            root_logger.removeHandler(handler)
