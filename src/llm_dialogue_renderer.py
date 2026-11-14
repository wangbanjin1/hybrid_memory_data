"""Optional LLM-based natural language dialogue renderer (DashScope / DeepSeek)."""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openai import OpenAI

from src.templates.llm_prompts import (
    DASHSCOPE_BASE_URL,
    DEEPSEEK_BASE_URL,
    DEFAULT_DASHSCOPE_MODEL,
    DEFAULT_DEEPSEEK_MODEL,
    DIALOGUE_SIMULATE_SYSTEM_PROMPT,
    DIALOGUE_SIMULATE_USER_TEMPLATE,
    FORBIDDEN_MACHINE_WORDS,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class LLMConfig:
    """Resolved OpenAI-compatible LLM endpoint configuration."""

    provider: str
    api_key: str
    base_url: str
    model: str


def _load_local_dotenv(project_root: Path) -> None:
    """Load key=value pairs from .env into os.environ without overwriting."""
    env_path = project_root / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        cleaned = val.strip().strip('"').strip("'")
        if key.strip() and cleaned:
            os.environ.setdefault(key.strip(), cleaned)


def resolve_llm_config(project_root: Path | None = None) -> LLMConfig:
    """Resolve DashScope (deepseek-v4.1-flash) or DeepSeek (deepseek-flash) config."""
    root = project_root or Path(__file__).resolve().parent.parent
    _load_local_dotenv(root)

    dash_key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if dash_key:
        return LLMConfig(
            provider="dashscope",
            api_key=dash_key,
            base_url=os.environ.get("LLM_BASE_URL", DASHSCOPE_BASE_URL),
            model=os.environ.get("LLM_MODEL", DEFAULT_DASHSCOPE_MODEL),
        )

    ds_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if ds_key:
        return LLMConfig(
            provider="deepseek",
            api_key=ds_key,
            base_url=os.environ.get("LLM_BASE_URL", DEEPSEEK_BASE_URL),
            model=os.environ.get("LLM_MODEL", DEFAULT_DEEPSEEK_MODEL),
        )

    raise RuntimeError(
        "Missing API key: set DASHSCOPE_API_KEY (for deepseek-v4.1-flash) "
        "or DEEPSEEK_API_KEY (for deepseek-flash) in environment or .env."
    )


def parse_and_validate_turns(
    raw_text: str,
    draft_turns: list[dict[str, Any]],
    forbidden_turn1_values: list[str] | None = None,
) -> list[dict[str, Any]] | None:
    """Parse LLM JSON output and verify turn/intent, no cell leak, and isolation invariants."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        return None

    turns = payload.get("turns") if isinstance(payload, dict) else None
    if not isinstance(turns, list) or len(turns) != len(draft_turns):
        return None

    forbidden_t1 = [v for v in (forbidden_turn1_values or []) if v and v != "默认流畅"]
    validated: list[dict[str, Any]] = []
    for idx, (orig, cand) in enumerate(zip(draft_turns, turns, strict=True)):
        if not isinstance(cand, dict):
            return None
        if (
            cand.get("turn_id") != orig["turn_id"]
            or cand.get("role") != orig["role"]
            or cand.get("intent") != orig["intent"]
        ):
            return None
        content = cand.get("content")
        if not isinstance(content, str) or not content.strip() or "46000" in content:
            return None
        if any(bad in content for bad in FORBIDDEN_MACHINE_WORDS):
            return None
        if idx == 0 and any(val in content for val in forbidden_t1):
            return None
        validated.append(
            {
                "turn_id": orig["turn_id"],
                "role": orig["role"],
                "intent": orig["intent"],
                "content": content.strip(),
            }
        )
    return validated


class LLMDialogueRenderer:
    """Stateless wrapper around OpenAI-compatible chat completions with retry."""

    def __init__(self, config: LLMConfig, max_retries: int = 2) -> None:
        self.config = config
        self.max_retries = max_retries
        self.client = OpenAI(api_key=config.api_key, base_url=config.base_url, timeout=45.0)
        self.total_calls = 0
        self.fallback_count = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def rewrite_turns(
        self,
        draft_turns: list[dict[str, Any]],
        context: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Generate dialogue turns from isolated views and turn skeleton via LLM."""
        iso = context.get("isolated_views") or {}
        u_view = iso.get("user_private_view", {})
        a_view = iso.get("agent_observable_view", {})
        skeleton = [{"turn_id": t["turn_id"], "role": t["role"], "intent": t["intent"]} for t in draft_turns]
        user_prompt = DIALOGUE_SIMULATE_USER_TEMPLATE.format(
            occupation=context.get("occupation", "未知"),
            tone=context.get("tone", "自然口语"),
            catchphrases=context.get("catchphrases", "老样子、稳一点"),
            typical_habits=context.get("typical_habits", "简明直接表达诉求"),
            role=context.get("role", "evidence"),
            timestamp=context.get("timestamp", ""),
            user_view_json=json.dumps(u_view, ensure_ascii=False),
            agent_view_json=json.dumps(a_view, ensure_ascii=False),
            turn_skeleton_json=json.dumps(skeleton, ensure_ascii=False),
        )
        forbidden_t1 = u_view.get("turn1_forbidden_values", [])
        for attempt in range(self.max_retries + 1):
            try:
                resp = self.client.chat.completions.create(
                    model=self.config.model,
                    messages=[
                        {"role": "system", "content": DIALOGUE_SIMULATE_SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.7,
                    response_format={"type": "json_object"},
                )
                self.total_calls += 1
                if resp.usage:
                    self.prompt_tokens += resp.usage.prompt_tokens or 0
                    self.completion_tokens += resp.usage.completion_tokens or 0
                raw = resp.choices[0].message.content or ""
                parsed = parse_and_validate_turns(raw, draft_turns, forbidden_t1)
                if parsed is not None:
                    return parsed
                logger.warning("LLM output failed isolation/intent validation (attempt %d)", attempt + 1)
            except Exception as exc:  # noqa: BLE001
                logger.warning("LLM call failed (attempt %d): %s", attempt + 1, exc)
                time.sleep(0.5 * (attempt + 1))

        self.fallback_count += 1
        return draft_turns


def render_hybrid_llm_file(
    input_path: Path,
    skeletons_path: Path,
    output_path: Path,
    max_samples: int | None = None,
    renderer: LLMDialogueRenderer | None = None,
) -> dict[str, Any]:
    """Rewrite dialogue records in hybrid_dataset.json using configured LLM."""
    dataset = json.loads(input_path.read_text(encoding="utf-8"))
    skeletons_raw = json.loads(skeletons_path.read_text(encoding="utf-8")).get("personas", [])
    profile_map = {
        p["persona_id"]: p.get("static_profile", {})
        for p in skeletons_raw
    }

    active_renderer = renderer or LLMDialogueRenderer(resolve_llm_config())
    samples = copy.deepcopy(dataset.get("samples", []))
    if max_samples is not None:
        samples = samples[:max_samples]

    dialogue_nodes_rendered = 0
    for sample in samples:
        pid = sample["persona_id"]
        unobs = sample.get("unobserved_dims", [])
        static_prof = profile_map.get(pid, {})
        occupation = static_prof.get("occupation", "未知")
        speech = static_prof.get("speech_style", {})
        for rec in sample.get("records", []):
            if rec.get("carrier") != "dialogue":
                continue
            draft = rec.get("dialogue_turns", [])
            ctx = {
                "occupation": occupation,
                "tone": speech.get("tone", "自然口语"),
                "catchphrases": speech.get("catchphrases", "老样子、稳一点"),
                "typical_habits": speech.get("typical_habits", "简明直接表达诉求"),
                "role": rec.get("role", "evidence"),
                "timestamp": rec.get("timestamp", ""),
                "isolated_views": rec.get("isolated_views", {}),
            }
            rec["dialogue_turns_draft"] = draft
            rec["dialogue_turns"] = active_renderer.rewrite_turns(draft, ctx)
            dialogue_nodes_rendered += 1

    out_payload = {
        "schema_version": dataset.get("schema_version", "1.0"),
        "source_file": input_path.name,
        "llm_provider": active_renderer.config.provider,
        "llm_model": active_renderer.config.model,
        "sample_count": len(samples),
        "dialogue_nodes_rendered": dialogue_nodes_rendered,
        "token_usage": {
            "total_calls": active_renderer.total_calls,
            "fallback_count": active_renderer.fallback_count,
            "prompt_tokens": active_renderer.prompt_tokens,
            "completion_tokens": active_renderer.completion_tokens,
        },
        "samples": samples,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(out_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(
        "LLM rendered %d dialogue nodes across %d samples using %s (%s) -> %s",
        dialogue_nodes_rendered,
        len(samples),
        active_renderer.config.model,
        active_renderer.config.provider,
        output_path,
    )
    return out_payload
