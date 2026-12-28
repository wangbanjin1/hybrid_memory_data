"""One-click runner for Stage 5 (8 controlled experiments + 5-tier 65-task ledger)."""

from __future__ import annotations

import csv
import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from src.pipeline.stage5_experiments import run_all_stage5_experiments

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "动态评测样本重构" / "能力与八组实验"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _summarize_exp_rows(exps: list[dict[str, Any]]) -> list[dict[str, str]]:
    e1, e2, e3, e4, e5, e6, e7, e8 = exps
    return [
        {
            "实验编号": "实验1",
            "实验名称": "粒度和组合",
            "核心实测结果": (
                f"小空间穷举 {e1['小空间穷举数']} 与递归展开 {e1['递归展开数']} 完全一致={e1['完全一致']}；"
                f"现行因子树末端可达 {e1['现行因子树末端可达']}/572"
            ),
        },
        {
            "实验编号": "实验2",
            "实验名称": "画像池承载力",
            "核心实测结果": (
                f"300份画像5种子均值：原始复用 {e2['原始复用率']['均值']:.1%}、"
                f"派生补充 {e2['派生补充率']['均值']:.1%}、条件合成 {e2['条件合成率']['均值']:.1%}、"
                f"冲突 {e2['事实冲突率']['均值']:.1%}"
            ),
        },
        {
            "实验编号": "实验3",
            "实验名称": "匹配策略",
            "核心实测结果": (
                f"需求适配率5种子均值：随机 {e3['策略对照']['随机选择']['需求适配率']['均值']:.1%}，"
                f"复用优先 {e3['策略对照']['复用次数优先']['需求适配率']['均值']:.1%}，"
                f"多维匹配 {e3['策略对照']['多维匹配排序']['需求适配率']['均值']:.1%}，"
                f"多维匹配加条件合成 {e3['策略对照']['多维匹配加条件合成']['需求适配率']['均值']:.1%}"
            ),
        },
        {
            "实验编号": "实验4",
            "实验名称": "召回与成本",
            "核心实测结果": (
                f"top_3/5/10 最优候选遗漏率均为 {e4['截断对照']['top_3']['最优候选遗漏率']['均值']:.1%}；"
                f"需求缓存命中率 {e4['截断对照']['top_3']['需求缓存命中率']['均值']:.1%}；"
                f"外部模型调用 0 次，费用 0 元"
            ),
        },
        {
            "实验编号": "实验5",
            "实验名称": "故事线结构",
            "核心实测结果": (
                f"17条故事线：含支线 {e5['含支线故事线数']} 条、跨源混合证据 {e5['跨源混合证据故事线数']} 条、"
                f"去重拓扑 {e5['去重拓扑种类数']} 种（同构率 {e5['结构同构率']:.1%}）"
            ),
        },
        {
            "实验编号": "实验6",
            "实验名称": "三形态与动态会话",
            "核心实测结果": (
                f"三形态（非结构化/半结构化/结构化）等义一致={e6['三形态等义一致']}；"
                f"动态边界正反例通过 {e6['动态边界正反例通过']}"
            ),
        },
        {
            "实验编号": "实验7",
            "实验名称": "标准与实际状态演进及错误传播",
            "核心实测结果": (
                f"6类注入故障正确归因与拦截 {e7['正确归因与拦截数']}/{e7['注入故障数']}"
                f"（{e7['准确率']:.1%}）"
            ),
        },
        {
            "实验编号": "实验8",
            "实验名称": "覆盖与边际收益",
            "核心实测结果": (
                f"预算40条5种子均值：增量调度覆盖 {e8['预算对照']['预算_40']['增量调度覆盖率']['均值']:.1%}"
                f"（重复 {e8['预算对照']['预算_40']['增量调度重复率']['均值']:.1%}），"
                f"纯随机覆盖 {e8['预算对照']['预算_40']['纯随机覆盖率']['均值']:.1%}"
                f"（重复 {e8['预算对照']['预算_40']['纯随机重复率']['均值']:.1%}）"
            ),
        },
    ]


def generate_stage5_artifacts(out_dir: Path = OUT_DIR) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = run_all_stage5_experiments()

    res_json = out_dir / "八组实验结果.json"
    res_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    ledger = payload["五层口径任务分账"]
    ledger_csv = out_dir / "五层口径任务分账.csv"
    with ledger_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ledger[0].keys()))
        w.writeheader()
        w.writerows(ledger)

    summary_rows = _summarize_exp_rows(payload["八组实验"])
    summary_csv = out_dir / "八组实验汇总表.csv"
    with summary_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["实验编号", "实验名称", "核心实测结果"])
        w.writeheader()
        w.writerows(summary_rows)

    tagged_tasks = sum(1 for r in ledger if r["历史已标注数"] > 0)
    struct_tasks = sum(1 for r in ledger if r["请求结构通过数"] > 0)
    joint_tasks = sum(1 for r in ledger if r["三方联合候选数"] > 0)
    exec_tasks = sum(1 for r in ledger if r["动态协议可执行"])

    report_lines = [
        "# 第五阶段验收报告：能力映射五层分账与八组对照实验",
        "",
        "## 一、65 项任务五层口径分账（严禁以标注或结构通过代替真实模型通过）",
        "",
        "| 口径层级 | 覆盖任务数 | 说明 |",
        "|---|---:|---|",
        f"| 1. 历史已标注（Tagged） | {tagged_tasks} / 65 | 存量 4 批 326 条请求中主任务标签出现 |",
        f"| 2. 请求级结构通过（Evidenced-Struct） | {struct_tasks} / 65 | 实际历史单据与字段满足任务结构核查 |",
        f"| 3. 三方联合候选（Evidenced-Joint） | {joint_tasks} / 65 | 规划条件与实际结构同时齐全 |",
        f"| 4. 动态协议可执行（Executable） | {exec_tasks} / 65 | 常规任务池已接入统一动态协议（留出池 12 项单列） |",
        "| 5. 真实智能体已执行 / 通过（Executed / Passed） | 0 / 65 | 尚未接入真实被测智能体，真实准确率与时延保留为空 |",
        "",
        "## 二、八组对照实验实测结果（随机实验均为 5 组固定种子：11, 23, 37, 53, 71）",
        "",
        "| 编号 | 实验名称 | 核心实测结果 |",
        "|---|---|---|",
    ]
    for row in summary_rows:
        report_lines.append(f"| {row['实验编号']} | {row['实验名称']} | {row['核心实测结果']} |")
    report_lines.extend(
        [
            "",
            "## 三、边界声明与复跑方式",
            "",
            "- 本轮实验全程离线确定性执行，**外部模型调用 0 次，费用 0 元**，不填写模拟账单或模拟时延。",
            "- 一键复跑命令：`python -m scripts.run_stage5_experiments`",
        ]
    )
    report_md = out_dir / "阶段五验收报告.md"
    report_md.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    hashes = {p.name: _sha256(p) for p in (res_json, ledger_csv, summary_csv, report_md)}
    (out_dir / "产物哈希.json").write_text(
        json.dumps(hashes, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    logger.info("Stage 5 artifacts generated in %s", out_dir)
    return {
        "hashes": hashes,
        "summary": summary_rows,
        "ledger_counts": (tagged_tasks, struct_tasks, joint_tasks),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    generate_stage5_artifacts()
