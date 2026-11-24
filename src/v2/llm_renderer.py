"""Real DeepSeek API dialogue & probe renderer for V2 dataset (DashScope deepseek-v4.1-flash / DeepSeek)."""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import sys
import time
from typing import Any

import httpx

from src.v2.prompts import V2_DIALOGUE_RENDER_SYSTEM, V2_PROBE_RENDER_SYSTEM

logger = logging.getLogger(__name__)


def resolve_deepseek_endpoint() -> dict[str, str]:
    """优先使用 DEEPSEEK_API_KEY（官方），否则复用百炼 deepseek-v4.1-flash。"""
    ds_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if ds_key:
        return {
            "provider": "deepseek",
            "base_url": os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
            "api_key": ds_key,
            "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        }
    sys.path.insert(0, r"D:\coding\memory_system\src")
    from memory_system.core.config import DEFAULT_CONFIG

    dash_key = os.environ.get("DASHSCOPE_API_KEY", "").strip() or DEFAULT_CONFIG["llm"]["api_key"]
    return {
        "provider": "dashscope",
        "base_url": DEFAULT_CONFIG["llm"]["base_url"],
        "api_key": dash_key,
        "model": "deepseek-v4.1-flash",
    }


class DeepSeekV2Renderer:
    """真实调用 DeepSeek 模型对 V2 对话节点与 Stage B 探针做自然口语润色。"""

    def __init__(self) -> None:
        self.cfg = resolve_deepseek_endpoint()
        self.http = httpx.Client(timeout=httpx.Timeout(60.0, connect=15.0))
        self.usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "fallbacks": 0}

    def _call_json(self, system: str, user: str, max_tokens: int = 600) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {self.cfg['api_key']}", "Content-Type": "application/json"}
        payload: dict[str, Any] = {
            "model": self.cfg["model"],
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.4,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        if self.cfg["provider"] == "dashscope":
            payload["enable_thinking"] = False
        for attempt in range(3):
            try:
                resp = self.http.post(f"{self.cfg['base_url']}/chat/completions", headers=headers, json=payload)
                resp.raise_for_status()
                body = resp.json()
                u = body.get("usage") or {}
                self.usage["calls"] += 1
                self.usage["prompt_tokens"] += u.get("prompt_tokens", 0)
                self.usage["completion_tokens"] += u.get("completion_tokens", 0)
                raw = body["choices"][0]["message"]["content"] or ""
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.DOTALL)
                return json.loads(cleaned)
            except Exception as exc:
                if attempt == 2:
                    logger.warning("DeepSeek render failed after retries: %s", exc)
                    self.usage["fallbacks"] += 1
                    return {}
                time.sleep(1.5)
        return {}

    def render_sample(self, sample: dict[str, Any]) -> dict[str, Any]:
        out = copy.deepcopy(sample)
        archetype = out["profile"]["archetype"]

        # 1) 润色 Stage A 全部 dialogue 节点
        for ev in out["stage_a_events"]:
            if ev["carrier"] != "dialogue":
                continue
            draft = copy.deepcopy(ev["dialogue_turns"])
            ev["dialogue_turns_draft"] = draft
            prompt = json.dumps(
                {"archetype": archetype, "role": ev["role"], "venue": ev.get("venue"), "draft_turns": draft},
                ensure_ascii=False,
            )
            res = self._call_json(V2_DIALOGUE_RENDER_SYSTEM, prompt, max_tokens=600)
            turns = res.get("turns")
            if isinstance(turns, list) and len(turns) == len(draft) and all(
                isinstance(t, dict) and t.get("content") and "46000" not in t["content"] for t in turns
            ):
                ev["dialogue_turns"] = [{"role": d["role"], "content": t["content"].strip()} for d, t in zip(draft, turns)]
            else:
                self.usage["fallbacks"] += 1

        # 2) 润色 Stage B 全部测试探针首轮问句（带严格防隐藏槽位泄露校验）
        for case in out.get("stage_b_eval_cases", []):
            draft_q = case["user_turn1"]
            case["user_turn1_draft"] = draft_q
            forbidden: list[str] = ["46000", "MOS", "mos"]
            sim = case.get("user_simulator_spec") or {}
            for v in (sim.get("hidden_slots") or {}).values():
                if v is not None:
                    forbidden.append(str(v))
            for tok in sim.get("extra_forbidden_tokens") or []:
                forbidden.append(str(tok))
            prompt = json.dumps(
                {"archetype": archetype, "draft_user_turn1": draft_q, "forbidden_tokens": forbidden},
                ensure_ascii=False,
            )
            res = self._call_json(V2_PROBE_RENDER_SYSTEM, prompt, max_tokens=300)
            new_q = str(res.get("user_turn1") or "").strip()
            leaked = any(tok in new_q for tok in forbidden if tok and tok not in draft_q)
            if new_q and not leaked:
                case["user_turn1"] = new_q
            else:
                if leaked:
                    logger.warning("Blocked leaked render on %s, kept draft", case["case_id"])
                self.usage["fallbacks"] += 1

        return out
