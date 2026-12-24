"""Shared pytest fixtures and layer auto-tagging for decoupled L1-L8 test suites."""

from __future__ import annotations

from pathlib import Path

import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Automatically attach L1-L8 / meta_gate markers based on parent subfolder."""
    for item in items:
        parts = Path(str(item.fspath)).parts
        for part in parts:
            if part.startswith(("L1_", "L2_", "L3_", "L4_", "L5_", "L6_", "L7_", "L8_")):
                item.add_marker(getattr(pytest.mark, part[:2]))
            elif part == "meta_gate":
                item.add_marker(pytest.mark.meta_gate)
