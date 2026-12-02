"""Tests for strict declarative config validation and Excel + override registry sync."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.pipeline.config import load_config
from src.pipeline.registry_sync import load_effective_registry


def test_unknown_config_key_fails_fast(tmp_path: Path) -> None:
    bad_preset = tmp_path / "bad.json"
    bad_preset.write_text(json.dumps({"ratios": {"nonexistent_ratio": 0.5}}), encoding="utf-8")
    with pytest.raises(ValueError, match="UNKNOWN_CONFIG_KEY"):
        load_config(preset_path=bad_preset)


def test_cli_ratio_overrides_work() -> None:
    cfg = load_config(
        preset_path="configs/presets/minimal_20.json",
        cli_overrides=[
            "ratios.requires_memory_ratio=0.6",
            "ratios.positive_ratio=0.7",
            "ratios.composite_ratio=0.45",
        ],
    )
    assert cfg["ratios"]["requires_memory_ratio"] == 0.6
    assert cfg["ratios"]["positive_ratio"] == 0.7
    assert cfg["ratios"]["composite_ratio"] == 0.45


def test_override_add_and_disable_dimensions_without_modifying_registry(tmp_path: Path) -> None:
    ov_file = tmp_path / "override.json"
    ov_file.write_text(
        json.dumps(
            {
                "disabled_dimensions": ["E4"],
                "dimension_overrides": {"M1": {"quota_weight": 2.5}},
                "custom_dimensions": [
                    {
                        "code": "X1",
                        "module": "自定义扩展",
                        "name": "自定义多端同步测试",
                        "quota_weight": 1.2,
                        "positive_primitive": "m1_preference_promotion",
                        "negative_primitive": "f2_cold_start_no_guess",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cfg = load_config(
        preset_path="configs/presets/minimal_20.json",
        cli_overrides=[f"paths.override_file={json.dumps(str(ov_file))}"],
    )
    reg = load_effective_registry(cfg, force_sync=False)
    by_code = {d["code"]: d for d in reg["minimal_dimensions"]}
    assert by_code["E4"]["enabled"] is False
    assert by_code["M1"]["quota_weight"] == 2.5
    assert "X1" in by_code and by_code["X1"]["enabled"] is True
