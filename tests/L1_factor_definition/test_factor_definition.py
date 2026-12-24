"""L1 Factor Definition contracts: 4 dimensions, 4 scenarios, service metrics, app catalog, policies, and 65 tasks."""

from __future__ import annotations

import importlib
import json
from itertools import product
from pathlib import Path

import pytest

from src.assessment_plan.factors import METRICS, RULES, TASKS
from src.assessment_plan.planner import thresholds
from src.assessment_plan.scene_routes import domains

ROOT = Path(__file__).resolve().parents[2]
TREE = json.loads((ROOT / "因子树/因子树.json").read_text(encoding="utf-8-sig"))
ROUTER = importlib.import_module("因子组合实验.routing")
ELEMENTS = {
    "故事线": "时间轴 初始状态 历史事件与证据 事件关系 状态演进",
    "场景任务": "业务与应用 时间 任务/工具参数 业务约束",
    "交互过程": "交互轮数 单轮交互行为",
    "意图表达": "话语铺垫 诉求主干 信息呈现 句式修饰 节奏噪声",
}
ROOTS = {d["名称"]: d for d in TREE["维度"]}


def walk(node):
    yield node
    for child in node["子项"]:
        yield from walk(child)


INDEX = {n["路径"]: n for d in TREE["维度"] for n in walk(d)}


def cases(rows):
    return pytest.mark.parametrize("case", [
        pytest.param(row, id=str(i)) for i, row in enumerate(rows, 1)
    ])


@cases(ELEMENTS)
def test_elements(case):
    assert list(ROOTS) == list(ELEMENTS) and len(TREE["维度"]) == 4
    assert [n["名称"] for n in ROOTS[case]["子项"]] == ELEMENTS[case].split()


@cases(["意图生成体验保障", "算网助端(toC)", "端网意图节能", "网内意图"])
def test_domain_status(case):
    assert len(domains()) == 4
    assert domains()[case] == (case == "意图生成体验保障")
    node = INDEX["场景任务 / 业务与应用 / " + case]
    if domains()[case]:
        assert {n["名称"] for n in node["子项"]} == {"业务类型", "目标应用", "子业务类型", "场景上下文"}
    else:
        assert node["状态"] == "意图占位" and not node["子项"]


def validate_service_metrics_row(case: str, row: dict) -> None:
    required, optional = [
        {"初始缓冲时长" if x == "初始缓冲" else x for x in row[k].split("、")}
        for k in ("必填指标", "可选指标")
    ]
    assert required and not required & optional and required | optional <= METRICS.keys()
    assert (required, optional) == (
        set(ROUTER.required_kqi_cn(case)), set(ROUTER.optional_kqi_cn(case))
    ), f"{case}必填与可选分类不一致，目录必填{sorted(required)}，路由必填{ROUTER.required_kqi_cn(case)}"
    if case == "语音通话":
        assert "分辨率" not in required and {"往返时延", "丢包率"} <= required, "语音通话必填指标契约错误"
    if case == "视频通话":
        assert {"分辨率", "往返时延"} <= required, "视频通话必填指标契约错误"


@cases(["开直播", "视频", "短视频", "云游戏", "会议", "游戏", "语音通话", "视频通话", "网页浏览", "大文件传输"])
def test_service_metrics(case):
    row, = [x for x in TREE["业务目录"] if x["业务类型"] == case]
    validate_service_metrics_row(case, row)


@pytest.mark.parametrize(
    "service_name,tampered_required,tampered_optional",
    [
        ("语音通话", "分辨率、往返时延、丢包率", "码率、卡顿率"),
        ("语音通话", "往返时延", "丢包率、码率、卡顿率"),
        ("视频通话", "往返时延、丢包率", "分辨率、码率、卡顿率"),
        ("视频通话", "往返时延", "码率、丢包率、卡顿率"),
    ],
    ids=["voice_adds_resolution", "voice_drops_loss", "video_swaps_with_voice", "video_drops_resolution"],
)
def test_voice_and_video_required_metrics_negative(service_name, tampered_required, tampered_optional):
    """语音视频必填反例：篡改语音/视频通话必填指标必须被契约校验拦截。"""
    row, = [dict(x) for x in TREE["业务目录"] if x["业务类型"] == service_name]
    row["必填指标"] = tampered_required
    row["可选指标"] = tampered_optional
    with pytest.raises(AssertionError):
        validate_service_metrics_row(service_name, row)


@cases(list(RULES["app_catalog"]))
def test_application(case):
    app = RULES["app_catalog"][case]
    assert app["business_id"] in RULES["businesses"]
    uses = app["sub_services"]
    assert uses and len(uses) == len(set(uses))
    for use in uses:
        assert "场景任务 / 业务与应用 / 意图生成体验保障 / 业务类型 / " + use in INDEX
        assert ROUTER.service[use] in RULES["businesses"] and ROUTER.support(use)


@cases(product(["short", "medium", "long"], [3, 4, 6]))
def test_policy(case):
    activity, cycle = case
    limits = thresholds({"activity": activity, "cycle_min": cycle})
    assert limits["C"] == cycle
    assert limits["H"] == {"short": 4, "medium": 5, "long": 7}[activity]


_TASK_COND_ALIASES = {
    "历史状态": {"历史范围"},
    "偏好状态": {"有效重复次数", "偏好变化方式"},
    "降档例外": {"场馆", "业务约束", "时间范围"},
    "复杂表达": {"节奏噪声", "句式修饰"},
    "经验状态": {"处理经验变更", "处理经验"},
    "参数数量": {"指标覆盖档位", "已指定参数", "参数数量"},
    "参数约束形式": {"参数约束形式", "已指定参数"},
    "参数类型": {"指标名称", "已指定参数"},
    "开始要求": {"开始要求", "时间"},
    "直播角色": {"直播角色", "业务类型", "场景上下文"},
    "画质要求": {"降级容忍度", "已指定参数"},
}


def validate_task_evidence_row(case: str, row: dict) -> None:
    assert row["任务"].split("（")[0] == TASKS[case]["title"].split("（")[0]
    assert all(row[k] for k in ("证据", "核对", "交互", "条件", "路径", "结论"))
    missing = sorted(set(row["路径"]) - INDEX.keys())
    assert not missing, "任务审核失效路径 " + "、".join(missing)
    conds = [c.split("＝")[0].strip() for c in row["条件"].split("；") if "＝" in c]
    path_segs = {seg for p in row["路径"] for seg in p.split(" / ")}
    missing_conds = [
        c for c in conds if not (({c} | _TASK_COND_ALIASES.get(c, set())) & path_segs)
    ]
    assert not missing_conds, f"合法路径错绑：任务 {case} 缺少条件因子绑定 {missing_conds}"
    expected_tokens = set(conds)
    for c in conds:
        expected_tokens |= _TASK_COND_ALIASES.get(c, set())
    task_cfg = TASKS[case]
    if any(task_cfg.get(k) for k in ("涉及记忆类别", "必须召回类别", "禁止召回类别")):
        expected_tokens.add("记忆需求形态")
    unrelated = [p for p in row["路径"] if not (set(p.split(" / ")) & expected_tokens)]
    assert not unrelated, f"合法路径错绑：任务 {case} 混入与条件无关路径 {unrelated}"


@cases(list(TASKS))
def test_task_evidence(case):
    assert len(TASKS) == len(TREE["任务审核"]) == 65
    row = TREE["任务审核"][list(TASKS).index(case)]
    validate_task_evidence_row(case, row)


def test_valid_path_misbinding_negative():
    """合法路径错绑反例：互换高频单据习惯与纯咨询拒写路径，或混入无关合法路径，均必须被拦截。"""
    task_keys = list(TASKS)
    habit_row = dict(TREE["任务审核"][task_keys.index("M1_POS_FREQ_HABIT")])
    consult_row = dict(TREE["任务审核"][task_keys.index("M1_NEG_CONSULT_REJECT")])

    # 1. 互换“高频单据提炼长期习惯”与“未执行纯咨询不误写入记忆”的合法证据路径（实测误放行案例）
    swapped_habit = dict(habit_row, 路径=list(consult_row["路径"]))
    swapped_consult = dict(consult_row, 路径=list(habit_row["路径"]))
    with pytest.raises(AssertionError, match="合法路径错绑"):
        validate_task_evidence_row("M1_POS_FREQ_HABIT", swapped_habit)
    with pytest.raises(AssertionError, match="合法路径错绑"):
        validate_task_evidence_row("M1_NEG_CONSULT_REJECT", swapped_consult)

    # 2. 替换为因子树中合法但与任务条件完全无关的路径
    unrelated_valid_path = next(p for p in INDEX if p.startswith("意图表达 / 句式修饰 / "))
    corrupted_row = dict(habit_row, 路径=[unrelated_valid_path])
    with pytest.raises(AssertionError, match="合法路径错绑"):
        validate_task_evidence_row("M1_POS_FREQ_HABIT", corrupted_row)
