# Hybrid Memory Data (`hybrid_memory_data`)

可配置化、高自动化的**“网元单据 + 多轮对话”双源混合记忆评测数据流水线**（对齐 13 项最小核心评测维度、表 1–表 5 统一规范及 `game_solving` 真实业务 KQI/MOS 口径）。

## 核心特性

1. **全参数声明式配置**：统一收敛于 `configs/default.json` + 覆盖式预设（`smoke_6.json` / `minimal_20.json` / `full_200.json`），支持 `--set` 命令行实时覆盖需/无需记忆比、正负例比、复合占比、三级求解复杂度目标、分区比例与 QC 阈值，未知配置键直接报错。
2. **双入口无痛维护维度**：`sync-registry` 自动检测参考 Excel 变更并同步到 `configs/dimensions_registry.json`，同时叠加 `configs/dimensions_override.json`（随时启停维度、调权或新增自定义维度，重同步 Excel 不覆盖局部修改）。
3. **真实业务规则真值引擎**：直接对齐 `game_solving` 6+2 业务大类、按业务分流的必选/可选 KQI 参数范围、`normal / vip / super_vip` 套餐基线与 `P1–P5` MOS 模型，随每次运行导出冻结 `read_only_env/`。
4. **结构化规格直出 + 两级自动质检**：`deepseek-v4.1-flash` 并发直出自然口语对话与问句，`text-embedding-v4` 执行同类提问余弦 `> 0.88` 自动重采样，`qwen3.7-plus` 执行异构 20% 语义清晰度抽检，失败带错因重试并触发缺口定向补采，严禁静默回退写死模板。
5. **双视图物理隔离导出 + 四板块交互式监控看板**：每次运行按 `run_id` 独立落盘 `agent_inputs/` 与 `eval_ground_truth/`（重载校验零泄题），并自动产出 `.lavish/runs/<run_id>/dashboard.html` 与跨批次趋势页 `.lavish/dashboard_index.html`。

## 快速运行

```bash
# 1. 同步 Excel 维度表至注册表
python -m src.pipeline sync-registry

# 2. 离线全链路骨架 + 质检 + 看板验证（零 API 费用）
python -m src.pipeline run --preset configs/presets/minimal_20.json --dry-run

# 3. 真实百炼 API 生成（需配置 DASHSCOPE_API_KEY 或仓库 .env）
python -m src.pipeline run --preset configs/presets/smoke_6.json
python -m src.pipeline run --preset configs/presets/minimal_20.json

# 4. 动态覆盖配比示例
python -m src.pipeline run --preset configs/presets/minimal_20.json --dry-run \
  --set ratios.requires_memory_ratio=0.6 --set ratios.positive_ratio=0.7

# 5. 运行全套单元测试
pytest -v
```
