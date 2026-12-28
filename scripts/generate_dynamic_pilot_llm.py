"""Small-sample (4 stories) real DashScope LLM pilot for the Stage 4-6 dynamic architecture."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from src.pipeline.config import load_config
from src.pipeline.dynamic_llm_generator import (
    build_five_pilot_skeletons,
    render_stories_with_llm,
    verify_rendered_stories,
)
from src.pipeline.llm_client import DashScopeClient

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "动态评测样本重构" / "动态样本小批试产"


def run_pilot_llm(out_dir: Path = OUT_DIR) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    llm_cfg = cfg["llm"]
    model = str(llm_cfg.get("dialogue_model") or llm_cfg.get("primary_model") or "deepseek-v4.1-flash")
    client = DashScopeClient(llm_cfg, cache_dir=out_dir / "cache")

    skeletons = build_five_pilot_skeletons()
    rendered = render_stories_with_llm(skeletons, client, model=model)
    verify = verify_rendered_stories(rendered)

    (out_dir / "动态样本_LLM渲染.json").write_text(
        json.dumps([s.model_dump() for s in rendered], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "三模式验证报告.json").write_text(
        json.dumps(verify, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "llm_usage.json").write_text(
        json.dumps(client.usage, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    lines = [
        "# 动态评测样本小批试产验收单（4 条真实百炼渲染样例）",
        "",
        f"- **渲染模型**：`{model}`",
        f"- **调用统计**：实际调用 `{client.usage['calls_by_model']}`，缓存命中 `{client.usage['cache_hits']}`，"
        f"估算费用 **¥{client.usage['estimated_cost_rmb']:.6f}**",
        "",
        "## 一、三模式与结构约束验证结果",
        "",
        "| 编号 | 场景名称 | 总事件 | 历史单据占比 | 约束达标 | 记忆专项 | 独立只读 | 连续联合 |",
        "|---|---|---:|---:|:---:|:---:|:---:|:---:|",
    ]
    for r in verify:
        ratio_str = f"{r['历史单据占比']:.1%}" if r["历史单据占比"] is not None else "空白历史"
        lines.append(
            f"| {r['故事线编号']} | {r['名称']} | {r['总事件数']} | {ratio_str} | "
            f"{'通过' if (r['长度与单据占比达标'] and r['半结构化八键校验']) else '失败'} | "
            f"{'通过' if r['记忆专项通过'] else '失败'} | "
            f"{'通过' if r['独立只读通过'] else '失败'} | "
            f"{'通过' if r['连续联合通过'] else '失败'} |"
        )
    lines.extend(["", "## 二、4 条样例渲染实录", ""])
    for st in rendered:
        lines.append(f"### {st.故事线编号} · {st.名称}")
        for ev in st.事件:
            body = ev.内容 if isinstance(ev.内容, str) else json.dumps(ev.内容, ensure_ascii=False)
            lines.append(f"- **[{ev.编号} · {ev.类型} · {ev.输入形态}]** {body}")
            for rule in ev.可按需披露:
                lines.append(f"  - 按需披露（`{rule.字段}` / {rule.触发动作}）：{rule.回复值}")
        lines.append("")

    (out_dir / "小批试产验收单.md").write_text("\n".join(lines), encoding="utf-8")
    logger.info(
        "Dynamic LLM pilot done: %d stories, cost=¥%.6f",
        len(rendered),
        client.usage["estimated_cost_rmb"],
    )
    return {"stories": rendered, "verify": verify, "usage": client.usage}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    run_pilot_llm()
