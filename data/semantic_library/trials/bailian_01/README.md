# 通用路由语义库去重与百炼扩充实验

建议保留 [333 条候选库](guarded.json) 继续审核。与 512 条基线相比减少 179 条（35.0%）。独立验证集正确直判数持平，首位场景命中减少两条，暂不替换当前版本。

| 方案 | 主表条数 | 开发集正确直判 / 170 | 专项正确直判 / 12 | 验证集正确直判 / 110 | 验证首位命中 / 100 | 训练样本首位命中 / 727 |
|---|---:|---:|---:|---:|---:|---:|
| 原库 | 512 | 99 | 7 | 58 | 100 | 649 |
| 仅去重 | 292 | 90 | 7 | 56 | 98 | 676 |
| 去重后扩充 | 327 | 90 | 9 | 58 | 98 | 704 |
| 恢复关键表达 | 333 | 99 | 9 | 58 | 98 | 704 |

## 样例取舍

仅合并同场景、同语义组、目标及槽位签名相同且 BGE 余弦相似度 ≥ 0.90 的样例。没有结构化标注的 100 条网内意图原样保留。另有 12 条独立域外参考不计入主表。初筛 [220 条合并记录](dedup.json)。按开发集原先正确、去重扩充后未能判对的查询，恢复 6 条原首位证据。最终合并 214 条。

四个类别各 12 份[组合计划](plans.json)，将业务目标、对象、约束和表达风格交给百炼 deepseek-v4.1-flash 渲染。qwen3.8-flash 拦下 4 条，二次复核排除 8 条，向量去重再排除 1 条。新增体验保障 10 条、算网助端 10 条、端网节能 8 条、域外 7 条。[原文及审查](candidates.json) · [复核记录](accepted.json) · [扩充版](expanded.json)

## 判定变化

- 专项中，网侧实时字幕和低电量时保留微信通知从升级变为正确确认。
- 验证集有两条视频连麦请求从升级变为正确确认。在线课堂画面模糊和分担本地推理负载各有一条由正确确认变为升级。两条推理卸载请求首位从算网助端变为网内意图，仍然升级。验证集最终 58 条直判正确、1 条直判错误、51 条升级。
- 训练样本首位命中提升主要来自算网助端，150/210 升至 201/210。该诊断排除了网内意图，按原文加查询前缀计算最高余弦分，不走判定规则。

开发、专项和验证均使用 intents 语义匹配入口、原阈值、四领域及域外参考。直判计算正确场景或域外拒识，升级不算正确。验证集另有 10 条应澄清的请求，不参与首位场景统计。未使用最终测试集。[逐条结果](results.json) · [统计](report.json)

## 复现

在当前仓根目录运行。下列 BGE 环境需有本地模型权重。第二步使用百炼，已有缓存按计划复用。查看已有结果直接打开本目录文件即可。

```powershell
$bge = 'D:/coding/intents/.venv-bge/Scripts/python.exe'
$consumer = 'D:/coding/intents-semantic-release/Standardization_v2'
& $bge -m scripts.semantic_ablation $consumer
python -m scripts.semantic_expand
python -m scripts.semantic_screen
& $bge -m scripts.semantic_ablation $consumer compare
python -m pytest -q tests/test_semantic_ablation.py tests/test_semantic_library.py tests/test_semantic_release.py
```

重新渲染后需重新核对原文与复核排除清单。本实验仅生成待审核数据，不更新服务索引。
