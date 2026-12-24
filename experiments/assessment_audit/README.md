# 评测因子组合、任务映射与任务选取验证实验说明

本目录（`experiments/assessment_audit/`）保存核心网联接 Agent 评测规划模块的完整验证实验设计、配置、脚本、基线与修正后原始记录、Excel 汇总表及最终结论报告。全程仅覆盖**特征因子组合 → 评测任务匹配 → 评测任务选取**三个规划阶段，不生成具体实例参数、对话原文、网元单据或记忆真值，不调用大模型。

## 一、实验范围与资料依据

- **特征因子来源**：`因子表/故事线因子表_五要素.xlsx`、`因子表/场景任务因子表.xlsx`、`因子表/意图表达因子表_五槽位.xlsx`、`因子表/交互过程因子表.xlsx` 及 `因子表/评测任务映射.md`。
- **AISF 能力基线**：`D:\coding\sharing\slides\storyline_methodology\minimal_eval_alignment_with_aisf.xlsx`。
- **被测配置与代码**：`configs/assessment_plan/`、`src/assessment_plan/factors.py`、`src/assessment_plan/planner.py`、`tests/test_assessment_plan.py`。
- **实验快照与对照**：
  - `baseline/`：修正前规划器与配置快照；
  - `before/`：修正前基线运行结果；
  - `after/`：修正后正式运行结果（含 71 份压缩原始记录与统计摘要）；
  - `snapshot/` 与 `replay/`：相同代码快照与独立复跑输出，用于逐文件 SHA-256 复现校验。

## 二、五大实验设计摘要

| 实验编号 | 实验目标 | 方法与规模 | 核心产物 |
| :--- | :--- | :--- | :--- |
| **实验一** | 特征因子体系审查与理论空间测算 | 逐项核对四张因子表与代码配置（共 260 条核查记录），区分默认取值与待审核取值，开展 92 个字段单因子扰动敏感性分析 | `after/inventory.json`、`after/sensitivity.json` |
| **实验二** | 因子组合遍历与合法性验证 | 全量验证 100,597 个跨字段取值对（其中默认取值对 96,006 个）；4 组关键多因子定向全量展开（周期规律 384、偏好更新 135、多源冲突 135、历史指代 18,648）；2 个固定随机种子（`411`、`827`）各执行 100,000 组分层候选遍历（每批 5,000 支持断点续跑） | `after/pairs.gz`、`after/focused.json`、`after/s411_*.gz`、`after/s827_*.gz` |
| **实验三** | 评测任务映射验证 | 覆盖全部 65 项规划任务（原 60 项 + 新增 5 项记忆任务；M3 随评测请求检查），逐项构造独立业务语义的正例与移除必要条件反例，叠加 228 个必要字段单字段移除消融及 22 项业务探查用例 | `after/cases.json`、`after/ablation.json`、`after/probes.json` |
| **实验四** | 容量约束与任务选取验证 | 遍历历史事件上限（5/10/20/50/100）× 请求上限（1/3/5/10/20）× 记忆依赖比例（0%/25%/50%/75%/100%）× 历史跨度（7/30/90/180/365 天）× 3 档活跃度 × 3 类历史任务池 = 5,625 个预算格（其中可行格 4,475 个），对比策略 A（随机）、B（覆盖优先不复用）、C（综合复用最优）并与穷举最优解对账 | `after/cap_*.gz` |
| **实验五** | 持续遍历与覆盖收敛性验证 | 2 个随机种子（`411`、`827`）各连续执行 10,000 次样本规划，在 100 / 500 / 1,000 / 3,000 / 5,000 / 10,000 节点记录累计覆盖与增量；对合并后未选中的 43 个默认取值执行定向复验与 14 条独立实验规则补充测试 | `after/c411_*.gz`、`after/c827_*.gz`、`after/trajectory.json`、`after/directed.json`、`after/supplement.json` |

## 三、核心脚本与复现命令

全部命令在仓库根目录 `d:\coding\hybrid_memory_data` 下执行，参数由 `experiments/assessment_audit/settings.json` 统一控制（`seeds=[411, 827]`、`sample=100000`、`steps=[100, 500, 1000, 3000, 5000, 10000]`）：

```powershell
# 1. 运行修正后全套验证实验（正反例、两两覆盖、10 万组采样、定向多因子、容量对照、1 万次收敛）
python experiments/assessment_audit/run.py check pairs sample focused capacity converge

# 2. 运行四表核对、敏感性、消融与定向补测
python experiments/assessment_audit/inventory.py
python experiments/assessment_audit/sensitivity.py
python experiments/assessment_audit/extra.py

# 3. 独立复跑并校验 71 份原始记录解压后 SHA-256 完全一致
python experiments/assessment_audit/run.py --replay check pairs sample focused capacity converge
python experiments/assessment_audit/summary.py

# 4. 生成 15 页审核用 Excel 并执行单元格级回读校验
python experiments/assessment_audit/tables.py
node experiments/assessment_audit/workbook.mjs experiments/assessment_audit

# 5. 运行全量单元测试，确认不影响既有流程
pytest -q
```

## 四、目录交付物清单

- [README.md](README.md)：本实验设计与复现说明
- [settings.json](settings.json)：固定随机种子、容量网格与收敛观察节点配置
- [问题清单与修改前后对比.md](问题清单与修改前后对比.md)：实验发现问题、修正依据与前后指标对比
- [实验报告.md](实验报告.md)：最终实验结论报告（直接回答 Q1–Q6 与验收对账）
- [评测规划验证结果.xlsx](评测规划验证结果.xlsx)：15 张子表的可直接审核汇总工作簿（覆盖要求中的 01–09 主表及 10–15 溯源附表）
- `after/`、`before/`、`replay/`：原始统计 JSON 与压缩明细记录（`after/replay-check.json` 证明 71/71 份解压内容完全一致）
