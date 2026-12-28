"""因子树、任务条件和历史归档的联合回归。"""

from collections import Counter

import pytest

from scripts.joint_review import rows, visibility
from scripts.phase_audit import read
from src.assessment_plan.evidence_paths import (
    FREQ_BRANCHES,
    KNOWN,
    REP,
    canonical,
    inspect_conditions,
)
from src.assessment_plan.planner import matches

tasks = read("configs/assessment_plan/tasks.json")
tree = read("因子树/因子树.json")
habit = tasks["M1_POS_FREQ_HABIT"]
normal = [
    REP + " / 刚达门槛 / 重复关系 / 同配置",
    FREQ_BRANCHES[1],
    "故事线 / 历史事件与证据 / 配置选择方式 / 用户自主选择",
    "故事线 / 历史事件与证据 / 事件执行状态 / 曾经生效 / 当前阶段 / 已结束",
]


@pytest.mark.parametrize("row", tree["任务审核"], ids=[x["任务"] for x in tree["任务审核"]])
def test_reachable(row):
    task = tasks[row["任务标识"]]
    assert task["检查路径"] == row["路径"]
    assert set(row["路径"]) <= KNOWN
    if "节假日" in task["conditions"]:
        assert "场景任务 / 时间 / 节假日" in row["路径"]
        assert not any("支线触发原因" in p for p in row["路径"])
    # 逐个必需条件核实有可观测取值，不声称全树能同时选中。
    universe = [
        p for p in KNOWN if not p.startswith("故事线 / 初始状态 / ") and not p.startswith(REP)
    ]
    tier = "偶发未达门槛" if task["conditions"].get("有效重复次数") == "weak" else "刚达门槛"
    universe.append(REP + " / " + tier + " / 重复关系 / 同配置")
    assert inspect_conditions(task, universe)[1] == []


def test_old_and_new_frequency():
    old = FREQ_BRANCHES[1] + " / 有效重复次数 / 刚达门槛 / 重复关系 / 同配置"
    assert canonical([old]) == sorted(normal[:2])
    assert canonical(canonical([old])) == canonical([old])
    assert not inspect_conditions(habit, normal)[1]
    assert not inspect_conditions(habit, [old, *normal[2:]])[1]


@pytest.mark.parametrize(
    "i,wrong",
    [
        (0, REP + " / 偶发未达门槛 / 重复关系 / 同配置"),
        (0, REP + " / 稳定高频 / 重复关系 / 不同配置"),
        (1, FREQ_BRANCHES[0]),
        (1, FREQ_BRANCHES[1].replace("重复归纳", "直接约定")),
        (2, normal[2].replace("用户自主选择", "系统默认")),
        (2, normal[2].replace("用户自主选择", "被动调整")),
        (3, "故事线 / 历史事件与证据 / 事件执行状态 / 仅咨询"),
    ],
)
def test_wrong_evidence(i, wrong):
    changed = normal.copy()
    assert wrong in KNOWN
    changed[i] = wrong
    assert inspect_conditions(habit, changed)[1]


def test_window():
    start = (
        "故事线 / 状态演进 / 偏好生命周期 / 已形成后演进 / 变化轨迹 / "
        "明确修改 / 变更期限 / 限期 / 观察窗口 / "
    )
    base = "故事线 / 历史事件与证据 / 事件证据来源 / 仅对话 / 历史输入形态 / 自然语言"
    for key, ok in [("M2_POS_DURING_TTL", "有效期内"), ("M2_POS_AFTER_TTL_OR_UPDATE", "到期之后")]:
        for test in ["有效期内", "到期之后", "变更之前"]:
            assert bool(inspect_conditions(tasks[key], [base, start + test])[1]) == (test != ok)


def test_habit_guard():
    f = dict(
        偏好生命周期="无偏好形成",
        有效重复次数=10,
        重复关系="同配置",
        配置选择方式="用户自主选择",
        事件执行状态="已结束",
    )
    limits = {"H": 5, "C": 4}
    assert "偏好生命周期与任务要求不符" in list(matches(f, habit, limits))
    f.update(偏好生命周期="已形成并保持", 形成来源="直接约定")
    assert "直接约定不能充当重复归纳证据" in list(matches(f, habit, limits))
    f["形成来源"] = "重复归纳"
    assert not list(matches(f, habit, limits))


def test_future_and_forbidden():
    case = dict(
        gold_evidence_node_ids=["1"],
        forbidden_evidence_node_ids=[],
        query_timestamp="2026-12-19 15:00:00",
    )
    events = {"1": {"uploaded_at": "2026-12-19 15:01:00"}}
    assert visibility(case, events) == "时点不可用"
    case["forbidden_evidence_node_ids"] = ["1"]
    assert visibility(case, events) == "必需与禁用重叠"


def test_replay():
    checks, requests = rows()
    assert (len(checks) - 1, len(requests) - 1) == (65, 326)
    assert sum(x[4] for x in checks[1:]) == 326
    assert Counter(x[6] for x in requests[1:]) == {"候选": 63, "待核": 263}
    assert sum(bool(x[-1]) for x in requests[1:]) == 32
    assert sum(x[8] == "引用已可见" for x in requests[1:]) == 157
