# 通用路由语义库

本仓维护样例、语义标注、发布数据和回归结果。intents 只保存 [release](release) 中的四个 JSON 文件。目录名取清单版本，已有版本不可覆盖。未审核数据仅用于离线实验，不自动替换服务索引。

## 数据范围

- 原库 500 条，兼容保留 100 条网内意图，此外独立维护 12 条域外参考。
- 增量 12 条，算网助端和域外各 6 条。主表共 512 条，额外域外参考不计入。
- 412 条结构化记录按 sample_id 对齐主表。网内意图未扩展。原文未给出的数值不补造。结构化标注供审核，不能直接继承为用户参数。
- 体验保障增强库是单独的业务库，本次不改动。详见[建模说明](../../素材库/离线语义库建模.md)。

## 增量维护

在 source/increment.json 追加独立编写的单意图样本。存量语义组在 source/group_labels.json 维护，同组改写共用一份核心语义，逐句定位证据。更新 scripts/semantic_release.py 中的发布版本后，在仓库根目录依次执行以下命令。

```powershell
python -m scripts.semantic_release
D:/coding/intents/.venv-bge/Scripts/python.exe -m scripts.semantic_replay D:/coding/intents/Standardization_v2
python -m pytest -q tests/test_semantic_library.py tests/test_semantic_release.py
python -m scripts.semantic_sync D:/coding/intents/Standardization_v2
```

回放需要本机 BGE 权重、FAISS 和对应版本的 intents 代码。默认从原文重建基线，也可以在回放命令末尾提供原始离线包目录。同步只复制数据，不提交、不替换线上文件。读取清单时按 LF 校验 JSON 内容。

## 本版回归

在 intents 的 bc430ea 上调用原有语义匹配入口，保留四领域、额外域外参考、查询变体和原判定阈值。仅输入标准化文本，无上游规则和历史证据。升级不计为正确直判。未运行独立测试集或端到端评测。

| 样本 | 扩充前正确直判 | 扩充后正确直判 | 错误直判变化 | 升级变化 |
|---|---:|---:|---:|---:|
| 开发集 170 条 | 99 | 99 | 6 → 6 | 65 → 65 |
| 专项 12 条 | 5 | 7 | 1 → 0 | 6 → 5 |

弱网接管和耳机语音两条由升级变为正确确认。虎牙解封由误判体验保障变为升级，尚未直接判域外。[回归记录](regression.json)保留发生变化的样例编号和判定原因。
