"""Generate a single-sample tree, offline trace and modeling notes."""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
EXP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.assessment_plan.hierarchical_planner import history_session, plan_hierarchical_sample  # noqa: E402
from src.assessment_plan.task_registry import TASK_META  # noqa: E402

from experiments.end_to_end_planning.static_space import catalogue, experiment  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# Note: ZERO hardcoded task_ids! All tasks are derived by Stage 3 (unified_matcher + planner.solve).
FLAGSHIP_SPEC: dict[str, Any] = {
    "sample_id": "FLAGSHIP_V3",
    "title": "五阶段分层建模旗舰样本（因子驱动匹配选取 · 周期保真 · 反向校验）",
    "scene_goal": "从零记忆出发：故事线骨架 → 场景任务与特征组合 → 映射与容量求解 → 按真实周期展开历史与统一门槛推演 → 构建请求并逐条反向校验",
    "seed": 411,
    "profile": {"activity": "medium", "pool": "regular", "min_ttl_days": 4},
    "capacity": {"events": 20, "days": 35, "requests": 5, "ratio": 0.4},
    "storyline": {
        "history_scope": "已有",
        "span_days": 35,
        "has_side_track": True,
        "has_noise_track": True,
        "cross_biz_rel": "不同业务",
        "layout_mode": "交替出现",
        "scene_link": "独立",
        "period": "周",
        "main_repeats": 5,
        "side_period": "周",
        "side_repeats": 4,
        "change_mode": "明确修改",
        "change_term": "限期",
        "change_scope": "单一场景",
        "pref_scope": "时段与地点组合",
        "noise_anomaly": "短单",
        "evidence_source": "对话与单据",
    },
    "tracks": {
        "main_app": "tencentmeeting",
        "side_app": "douyin",
        "noise_app": "wangzherongyao",
    },
    "candidate_request_slots": [
        {"slot_kind": "independent_multi", "app1": "weixin", "app2": "baidu_netdisk"},
        {"slot_kind": "reuse_main"},
        {"slot_kind": "override_main"},
        {"slot_kind": "reuse_side"},
        {"slot_kind": "clarify_unseen", "app1": "bilibili"},
    ],
}


def build_html(sample: dict[str, Any], replay_sha: str, spec=None) -> str:
    """Embed the complete trace for local, offline inspection."""
    template = (EXP_DIR / "sample_tree.html.tpl").read_text(encoding="utf8")
    data = {
        "factors": catalogue(),
        "cases": experiment(spec, sample, expanded=True, vary_side=True),
        "sessions": {
            f"{mode}/{first}/{second}": history_session(
                mode, [{"P4": first}] + ([{"P4": second}] if mode == "I2.1" else [])
            )
            for mode in ("I1.1", "I2.1")
            for first in ("P4_000", "P4_004", "P4_005")
            for second in (("P4_000", "P4_004", "P4_005") if mode == "I2.1" else ("P4_000",))
        },
        "sample": sample,
        "digest": replay_sha,
        "names": {k: v["title"] for k, v in TASK_META.items()},
    }
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return template.replace("__PAYLOAD__", payload)


def build_markdown(sample: dict[str, Any], replay_sha: str, out_path: Path) -> None:
    v = sample["validation"]
    st3 = sample["stage3_matching_selection"]
    lines = [
        "# 核心网联接 Agent 五阶段分层建模说明与核验",
        "",
        "## 静态因子与动态样本",
        "",
        "左侧静态因子树按故事线、场景任务、交互过程、意图表达展开，展示服务使用阶段、服务使用频率和逐项运行结果，过滤固定初态、待审核节点与派生校验项。因子字典表示可供设计的取值，支持生成的范围以当前规划器为准。",
        "",
        "静态建模页遍历主线重复次数、主线与支线应用、请求模式、信息呈现、偏好变化和重复间隔，共 432 个局部组合。日、周使用 35 天窗口，月使用 180 天。固定干扰线和其他请求。动态页可分别调整主线和支线的历史办理会话，每轮独立选择句式，纯单据事件无交互。会话只改变信息呈现，不改变最终选择和记忆依据。组合通过后进入动态建模页，在样本概览中可展开任务匹配与选取依据。以下统计仅对应默认样本。",
        "",
        "## 一、五阶段顺序（因子组合确定历史结构，评测任务指导事件细节）",
        "初始记忆始终为空，不参与因子遍历。评测任务可以独立选取。经验复用只使用本条历史中已验证的处理结果，不为补齐覆盖额外增加事件。",
        "",
        "1. **故事线骨架与可行性预检**：从零记忆状态出发，确定时间跨度、业务线结构（主线/支线/干扰线）、跨事件关系、周期粒度与演进轨迹；跨度或重复次数不满足最低构建约束时直接拒绝，绝不静默放宽。",
        "2. **场景任务与特征因子组合**：为主线、支线、干扰线各自独立分配场景任务，并生成候选请求特征组合（不硬编码任务编号）。",
        "3. **评测任务匹配与选取**：通过 `unified_matcher` 与 `planner.solve` 在任务树、关系表、容量限制、历史复用与覆盖缺口约束下自动匹配并选取评测任务；保留“情景/语义/程序/意图”能力轴，正交标注“正确复用 / 显式覆盖与防误用 / 依据不足与澄清”评测情形轴。",
        "4. **历史事件展开与记忆推演**：先按真实周期步长（按日 1 天 / 按周 7 天 / 按自然月同日，月底不足时取当月末日）分别确定主线和支线时间，再插入干扰事件；主线与支线统一执行周期门槛 C 与高频门槛 H 规则；仅网元单据事件不取交互与表达；在关键演进节点直接产出记忆形成与更新样本。",
        "5. **评测请求构建与反向校验**：构建不依赖记忆的独立评测请求（多业务须含 2 个及以上完整业务对象）与依赖记忆的跨会话评测请求（含完整 P1~P5 五槽位表达与随请求检索核查；显式覆盖不强制召回旧偏好），并用 `planner.matches()` 对每条请求执行必要条件反向校验。",
        "",
        "## 二、旗舰样本实测校验结果",
        "",
        f"- 实排历史事件：{v['actual_history_events']} 条（仅网元单据无交互 {v['ticket_only_events']} 条），实际跨度：{v['actual_max_span_days']} / {sample['capacity']['days']} 天。",
        f"- 实际周期排布间隔：{v['periodic_cadence_gaps']}。",
        f"- 阶段 3 求解选中任务：{len(st3['selected_ids'])} 项（重复引用 {st3['budget_ledger']['reuse_saved_events']} 条事件），互斥冲突：{v['mutex_violations']} 次。",
        f"- 三类样本产出：记忆状态检查样本 {v['memory_state_checks']} 条、独立评测请求 {v['independent_requests']} 条、跨会话评测请求 {v['cross_session_requests']} 条。",
        "- 题量按是否需要历史补参统计。独立澄清计入独立请求，显式覆盖属于带历史的对照题，也占独立配额。",
        "- 每条记录的 decisions 给出入选任务、题量归属、所需证据、历史节点编号和新增事件成本。证据不足和求解淘汰原因分别保存在 slot_matches 和 rejected。",
        "- 当前仅支持已实现的场景模板和证据类型。零互斥仅表示已定义的规则没有冲突。复用量按本次规划中各任务引用事件次数之和减去不同事件数计算。",
        f"- 反向校验：{'全部通过' if v['passed'] else v['errors']}；确定性复跑 SHA-256 = `{replay_sha[:16]}`。",
    ]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    s1 = plan_hierarchical_sample(FLAGSHIP_SPEC)
    s2 = plan_hierarchical_sample(FLAGSHIP_SPEC)
    h1 = hashlib.sha256(json.dumps(s1, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    h2 = hashlib.sha256(json.dumps(s2, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if h1 != h2:
        raise RuntimeError(f"旗舰样本复跑不一致: {h1} != {h2}")
    if not s1["validation"]["passed"]:
        raise RuntimeError(f"旗舰样本 反向校验未通过: {s1['validation']['errors']}")

    payload = {
        "version": "5.0-zero-start",
        "replay_sha256": h1,
        "replay_identical": True,
        "all_passed": True,
        "sample": s1,
    }
    (EXP_DIR / "hierarchical_samples_trace.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    html_out = EXP_DIR / "端到端规划双层追踪报告.html"
    html_out.write_text(build_html(s1, h1, FLAGSHIP_SPEC), encoding="utf-8")
    lavish_dir = ROOT / ".lavish"
    lavish_dir.mkdir(exist_ok=True)
    shutil.copy2(html_out, lavish_dir / "端到端规划双层追踪报告.html")
    from scripts.build_assessment_view import build

    build()
    build_markdown(s1, h1, EXP_DIR / "分层树形建模顺序说明.md")
    v = s1["validation"]
    logger.info(
        "5-stage flagship generated: events=%d, span=%dd, checks=%d, ind=%d, cross=%d, gaps=%s, sha=%s",
        v["actual_history_events"],
        v["actual_max_span_days"],
        v["memory_state_checks"],
        v["independent_requests"],
        v["cross_session_requests"],
        v["periodic_cadence_gaps"],
        h1[:16],
    )


if __name__ == "__main__":
    main()
