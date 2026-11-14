"""Unit tests for LLM dialogue renderer config, validation, and fallback."""

from __future__ import annotations

import json
from pathlib import Path

from src.llm_dialogue_renderer import parse_and_validate_turns, resolve_llm_config


def test_resolve_llm_config_prefers_dashscope(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dash-test-key")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-test-key")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)

    cfg = resolve_llm_config(project_root=tmp_path)
    assert cfg.provider == "dashscope"
    assert cfg.model == "deepseek-v4.1-flash"
    assert "dashscope.aliyuncs.com" in cfg.base_url


def test_resolve_llm_config_falls_back_to_deepseek(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-test-key")
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)

    cfg = resolve_llm_config(project_root=tmp_path)
    assert cfg.provider == "deepseek"
    assert cfg.model == "deepseek-flash"
    assert "api.deepseek.com" in cfg.base_url


def test_parse_and_validate_turns_rejects_intent_mutation() -> None:
    draft = [
        {"turn_id": 1, "role": "user", "intent": "Report_Issue", "content": "卡了"},
        {"turn_id": 2, "role": "assistant", "intent": "Acknowledge", "content": "好的"},
    ]
    bad_raw = json.dumps(
        {
            "turns": [
                {"turn_id": 1, "role": "user", "intent": "Report_Issue", "content": "有点卡"},
                {"turn_id": 2, "role": "assistant", "intent": "WrongIntent", "content": "收到"},
            ]
        }
    )
    assert parse_and_validate_turns(bad_raw, draft) is None


def test_parse_and_validate_turns_rejects_cell_id_leak() -> None:
    draft = [{"turn_id": 1, "role": "user", "intent": "Report_Issue", "content": "在地铁早高峰通勤车厢有点卡"}]
    bad_raw = json.dumps(
        {"turns": [{"turn_id": 1, "role": "user", "intent": "Report_Issue", "content": "我在4600040386A有点卡"}]}
    )
    assert parse_and_validate_turns(bad_raw, draft) is None


def test_parse_and_validate_turns_rejects_premature_disclosure() -> None:
    draft = [{"turn_id": 1, "role": "user", "intent": "Report_Issue", "content": "在地铁早高峰通勤车厢有点卡"}]
    bad_raw = json.dumps(
        {"turns": [{"turn_id": 1, "role": "user", "intent": "Report_Issue", "content": "帮我把时延压到<=50ms"}]}
    )
    assert parse_and_validate_turns(bad_raw, draft, forbidden_turn1_values=["<=50ms"]) is None
