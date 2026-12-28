"""版本迁移、次数边界与滚动账本隔离门禁。"""

import json
import os

import pytest

from scripts import factor_justification as old
from scripts.factor_transition import OUT, audit, frequency_checks, migrate
from src.assessment_plan.factors import TASKS
from src.web.routers.rolling import _cached


def test_archive_and_live_projection():
    assert (len(old.INDEX), len(old.LEAVES), len(old.ARCHIVE["约束"])) == (868, 573, 31)
    result = audit()
    assert result == json.loads(OUT.read_text(encoding="utf8"))
    assert result["原路径保留"] == 562 and len(result["路径拆分"]) == 11
    assert all(len(pair) == 2 for pair in result["路径拆分"].values())
    assert result["历史差分路径"] == 68 and result["当前枚举差分路径"] == 83
    assert len(result["新增差分路径"]) == 15 and not result["退出差分路径"]
    assert result["通过条件基线"] == 65
    assert len(result["次数门槛"]) == 18 and result["次数检查数"] == 124


@pytest.mark.parametrize("old_paths,new_paths", [(["甲"], ["甲", "乙"]), (["甲", "乙"], ["甲"])])
def test_missing_path_is_not_silently_discarded(old_paths, new_paths):
    with pytest.raises(ValueError, match="路径不完整"):
        migrate(old_paths, new_paths)


@pytest.mark.parametrize(
    "task,activity,valid",
    [
        ("M1_POS_FREQ_HABIT", "medium", [5, 6]),
        ("M1_PERIODIC", "medium", [4, 5]),
        ("M2_NEG_WEAK_FREQ", "medium", [1]),
        ("M2_NEG_WEAK_FREQ", "long", [1, 2]),
    ],
)
def test_count_boundary(task, activity, valid):
    checks = frequency_checks(TASKS[task], activity)
    assert [c["次数"] for c in checks if c["条件匹配"]] == valid


def test_cache_never_crosses_directories(tmp_path):
    key = ("value_metrics", None)
    for name in ("甲", "乙", "甲"):
        directory = tmp_path / name
        directory.mkdir(exist_ok=True)
        db = directory / "index.sqlite3"
        db.write_bytes(b"db")
        os.utime(db, (1700000000, 1700000000))
        assert _cached(directory, key, lambda name=name: name) == name


@pytest.mark.parametrize("name", ["index.sqlite3", "index.sqlite3-wal"])
def test_cache_expires_on_ledger_write(tmp_path, name):
    key = ("tag_facets", None)
    ledger = tmp_path / name
    ledger.write_bytes(b"first")
    assert _cached(tmp_path, key, lambda: 1) == 1
    assert _cached(tmp_path, key, lambda: 2) == 1
    ledger.write_bytes(b"second")
    assert _cached(tmp_path, key, lambda: 2) == 2
