"""DashScope OpenAI-compatible async/sync LLM & embedding client with disk cache and cost telemetry."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import re
import time
from pathlib import Path
from typing import Any

import httpx

from src.pipeline.config import REPO_ROOT

logger = logging.getLogger(__name__)

# Approximate DashScope RMB pricing per 1M tokens for dashboard telemetry estimates.
COST_PER_1M_RMB: dict[str, tuple[float, float]] = {
    "deepseek-v4.1-flash": (1.0, 2.0),
    "qwen3.7-plus": (2.0, 6.0),
    "qwen3.8-flash": (0.5, 1.5),
    "text-embedding-v4": (0.5, 0.0),
}


def load_dotenv_if_present() -> None:
    """Load key=value pairs from repo .env without overriding already-set environment variables."""
    env_path = REPO_ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class DashScopeClient:
    """Concurrent DashScope client supporting chat JSON generation, embeddings, caching, and usage tracking."""

    def __init__(self, llm_cfg: dict[str, Any], cache_dir: Path) -> None:
        load_dotenv_if_present()
        self.cfg = llm_cfg
        self.base_url = llm_cfg["base_url"].rstrip("/")
        key_env = llm_cfg.get("api_key_env", "DASHSCOPE_API_KEY")
        self.api_key = os.environ.get(key_env, "").strip()
        if not self.api_key:
            raise RuntimeError(
                f"Missing API key in environment variable '{key_env}' (or repo .env). "
                "Set it before running without --dry-run."
            )
        self.cache_dir = cache_dir / "llm_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.enable_cache = bool(llm_cfg.get("enable_cache", True))
        self.timeout = float(llm_cfg.get("timeout_sec", 60))
        self.concurrency = int(llm_cfg.get("concurrency", 12))
        self.usage: dict[str, Any] = {
            "calls_by_model": {},
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cache_hits": 0,
            "retries": 0,
            "errors": 0,
            "estimated_cost_rmb": 0.0,
        }

    def _cache_key(self, namespace: str, payload: dict[str, Any]) -> Path:
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        h = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / f"{namespace}_{h}.json"

    def _record_usage(self, model: str, p_tok: int, c_tok: int) -> None:
        self.usage["calls_by_model"][model] = self.usage["calls_by_model"].get(model, 0) + 1
        self.usage["prompt_tokens"] += p_tok
        self.usage["completion_tokens"] += c_tok
        in_price, out_price = COST_PER_1M_RMB.get(model, (1.5, 3.0))
        self.usage["estimated_cost_rmb"] = round(
            self.usage["estimated_cost_rmb"] + (p_tok * in_price + c_tok * out_price) / 1_000_000.0,
            6,
        )

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def _parse_json_content(self, raw: str) -> dict[str, Any]:
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw or "").strip(), flags=re.DOTALL)
        return json.loads(cleaned)

    def call_json_sync(
        self,
        model: str,
        system: str,
        user: str,
        max_tokens: int = 700,
        temperature: float | None = None,
        tag: str = "",
        bypass_cache: bool = False,
    ) -> dict[str, Any]:
        """Synchronous JSON completion call with caching and retries."""
        temp = float(self.cfg["temperature"] if temperature is None else temperature)
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temp,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "enable_thinking": False,
        }
        c_file = self._cache_key("chat", payload)
        if self.enable_cache and not bypass_cache and c_file.exists():
            self.usage["cache_hits"] += 1
            return json.loads(c_file.read_text(encoding="utf-8"))

        with httpx.Client(
            timeout=httpx.Timeout(self.timeout, connect=25.0),
            limits=httpx.Limits(max_connections=6, max_keepalive_connections=2),
        ) as client:
            for attempt in range(int(self.cfg.get("max_retries", 3))):
                try:
                    resp = client.post(f"{self.base_url}/chat/completions", headers=self._headers(), json=payload)
                    resp.raise_for_status()
                    body = resp.json()
                    u = body.get("usage") or {}
                    self._record_usage(model, int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0)))
                    parsed = self._parse_json_content(body["choices"][0]["message"]["content"])
                    if self.enable_cache:
                        c_file.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
                    return parsed
                except Exception as exc:
                    self.usage["retries"] += 1
                    logger.warning("LLM call failed (%s attempt %d): %r", tag or model, attempt + 1, exc)
                    time.sleep(1.5 * (attempt + 1))
        self.usage["errors"] += 1
        return {}

    async def _call_json_async(
        self,
        client: httpx.AsyncClient,
        sem: asyncio.Semaphore,
        model: str,
        system: str,
        user: str,
        max_tokens: int = 700,
        temperature: float | None = None,
        tag: str = "",
        bypass_cache: bool = False,
    ) -> dict[str, Any]:
        temp = float(self.cfg["temperature"] if temperature is None else temperature)
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temp,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "enable_thinking": False,
        }
        c_file = self._cache_key("chat", payload)
        if self.enable_cache and not bypass_cache and c_file.exists():
            self.usage["cache_hits"] += 1
            return json.loads(c_file.read_text(encoding="utf-8"))

        async with sem:
            for attempt in range(int(self.cfg.get("max_retries", 3))):
                try:
                    resp = await client.post(f"{self.base_url}/chat/completions", headers=self._headers(), json=payload)
                    resp.raise_for_status()
                    body = resp.json()
                    u = body.get("usage") or {}
                    self._record_usage(model, int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0)))
                    parsed = self._parse_json_content(body["choices"][0]["message"]["content"])
                    if self.enable_cache:
                        c_file.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
                    return parsed
                except Exception as exc:
                    self.usage["retries"] += 1
                    logger.warning("Async LLM call failed (%s attempt %d): %r", tag or model, attempt + 1, exc)
                    await asyncio.sleep(1.5 * (attempt + 1))
        self.usage["errors"] += 1
        return {}

    def batch_call_json(self, requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Run a batch of JSON completion requests concurrently under configured semaphore."""
        if not requests:
            return []

        async def _run() -> list[dict[str, Any]]:
            sem = asyncio.Semaphore(self.concurrency)
            limits = httpx.Limits(
                max_connections=max(24, self.concurrency * 2),
                max_keepalive_connections=max(8, self.concurrency),
                keepalive_expiry=15.0,
            )
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout, connect=25.0, pool=None),
                limits=limits,
            ) as client:
                coros = [
                    self._call_json_async(
                        client,
                        sem,
                        model=r["model"],
                        system=r["system"],
                        user=r["user"],
                        max_tokens=r.get("max_tokens", 700),
                        temperature=r.get("temperature"),
                        tag=r.get("tag", ""),
                        bypass_cache=r.get("bypass_cache", False),
                    )
                    for r in requests
                ]
                return await asyncio.gather(*coros)

        return asyncio.run(_run())

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed texts using configured DashScope embedding model (batched + cached + retried)."""
        if not texts:
            return []
        model = self.cfg["embedding_model"]
        dims = int(self.cfg.get("embedding_dimensions", 1024))
        results: list[list[float] | None] = [None] * len(texts)
        to_fetch: list[tuple[int, str]] = []

        for idx, t in enumerate(texts):
            c_file = self._cache_key("emb", {"model": model, "dimensions": dims, "text": t})
            if self.enable_cache and c_file.exists():
                self.usage["cache_hits"] += 1
                results[idx] = json.loads(c_file.read_text(encoding="utf-8"))
            else:
                to_fetch.append((idx, t))

        batch_size = 10
        with httpx.Client(
            timeout=httpx.Timeout(self.timeout, connect=25.0),
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=2),
        ) as client:
            for start in range(0, len(to_fetch), batch_size):
                chunk = to_fetch[start : start + batch_size]
                payload = {"model": model, "input": [t for _, t in chunk], "dimensions": dims}
                body = None
                for attempt in range(int(self.cfg.get("max_retries", 3))):
                    try:
                        resp = client.post(f"{self.base_url}/embeddings", headers=self._headers(), json=payload)
                        resp.raise_for_status()
                        body = resp.json()
                        break
                    except Exception as exc:
                        self.usage["retries"] += 1
                        logger.warning("Embedding call failed (attempt %d): %r", attempt + 1, exc)
                        time.sleep(1.5 * (attempt + 1))
                if not body:
                    self.usage["errors"] += 1
                    continue
                u = body.get("usage") or {}
                self._record_usage(model, int(u.get("prompt_tokens", 0)), 0)
                for (orig_idx, txt), emb_obj in zip(chunk, body["data"]):
                    vec = emb_obj["embedding"]
                    results[orig_idx] = vec
                    if self.enable_cache:
                        c_file = self._cache_key("emb", {"model": model, "dimensions": dims, "text": txt})
                        c_file.write_text(json.dumps(vec), encoding="utf-8")

        return [v or [] for v in results]
