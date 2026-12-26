"""Package the existing reports into one offline page without rerunning experiments."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / "评测集可视化"
MODEL = ROOT / "experiments/end_to_end_planning/端到端规划双层追踪报告.html"
GATE = ROOT / "测试门禁/门禁看板.html"
FACTORS = ROOT / "因子组合实验/因子组合实验全景图.html"
SAMPLING = VIEW / "子页面/组合调度与覆盖.html"
EVIDENCE = ROOT / "因子树/因子取值五类论证/因子取值五类论证.html"


def build(*, optional=False):
    if optional and not MODEL.exists():
        return
    model = MODEL.read_text(encoding="utf-8-sig")
    if 'id="combo"' not in model or 'id="home"' not in model:
        raise ValueError("建模报告缺少静态或动态入口")
    panels = {}
    for key, path in (("gate", GATE), ("factors", FACTORS), ("sampling", SAMPLING)):
        panels[key] = (path.read_text(encoding="utf-8-sig") if path.exists()
                       else f"<p>尚未生成{path.name}，请先运行对应脚本。</p>")
    if EVIDENCE.is_file():
        panels["evidence"] = EVIDENCE.read_text(encoding="utf-8-sig")
    payload = json.dumps(panels, ensure_ascii=False).replace("<", r"\u003c")
    addon = (VIEW / "导航.html.tpl").read_text(encoding="utf8").replace("__PANELS__", payload)
    page = model.rstrip().removesuffix("</html>")
    target = VIEW / "评测集建模与测试.html"
    with NamedTemporaryFile(mode="w", encoding="utf8", dir=VIEW, delete=False) as f:
        f.write(page + addon + "</html>")
    Path(f.name).replace(target)
    return target


if __name__ == "__main__":
    sys.stdout.write(f"{build()}\n")
