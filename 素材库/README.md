# 素材库

| 目录 | 用途 |
| --- | --- |
| 业务与应用 | 网侧训练业务目录、共用场景约束、域外及跨场景素材 |
| 时间 | 日期表达和时刻映射，训练规划直接读取 |
| 体验参数 | 保留原训练槽位试点配置，供旧版训练复现 |
| 意图表达 | 当前语义训练使用的片段、关系、表达风格、分词词典和域外请求 |
| 待审核素材 | 候选表达，不参与采样 |

## 维护

- 在项目根目录运行 `python -m scripts.expand_materials`，按等义替换规则扩增表达并去重。只改槽位标记外的文字。审核语义、自然度和适用业务后，将通过的“候选”对象加入 `意图表达/语义片段.json`，在候选记录中保留审核结论。
- 片段用 `{槽位名|原文|运算符|标准值|单位|角色}` 标记。关系用片段内从 1 起算的槽位序号。整句组装时重新计算位置和归属。
- 训练样本表达用户要求，允许超限诉求。执行规则仍由 `configs/default.json` 和 `src/pipeline/rule_engine.py` 管理。英文 BIO 代码由 `configs/semantic_slots.json` 管理。

## 训练

1. 先备份当前 `data/intent_training`。运行 `python -m scripts.semantic_training --render` 发起百炼新渲染，中断后使用 `--resume`。
2. 运行 `python -m scripts.semantic_training --build`，检查片段、标注和字面相似度后替换当前训练文件。只读取评测首轮输入作本地查重。
3. 运行 `python -m pytest -q tests/test_material_library.py tests/test_semantic_training.py`。
