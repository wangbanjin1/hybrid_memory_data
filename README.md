# Hybrid Memory Data (`hybrid_memory_data`)

以真实网元单据画像（`user_profiles.json`）为数值与行为锚点，结合两层故事维度因子（`two_layer_factors.csv`）与 `cross_memory_data` 的长程时间线规划思路，分步构建**“网元单据 + 多轮对话”双轨混合长程记忆数据集**。

## 分步构建路线（最小可行 → 逐步扩展）

1. **Step 1 · 原始画像清洗与锚点提取 (`profile_cleaner`)**
   - 输入：`data/raw/user_profiles.json`（20 名真实用户，4 维 29 字段）
   - 动作：整理种子结构、剥离 `_source: "pending"` 占位状态、显式记录缺失维度（`unobserved_dims`，服务于 `L2-14` 拒答边界测试）
   - 输出：`data/processed/seed_profiles.json`
2. **Step 2 · 行为反推语义骨架 (`persona_enricher`)**
3. **Step 3 · 长程时间线外推 (`timeline_planner`)**
4. **Step 4 · 双轨载体渲染与金标准快照 (`dual_track_renderer` / `llm_dialogue_renderer`)**

## 快速运行

```bash
python -m scripts.run_step1_clean
python -m scripts.run_step2_enrich
python -m scripts.run_step3_plan
python -m scripts.run_step4_render
pytest
```
