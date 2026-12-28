"""Prompt templates for L1/L2-anchored 4D evaluation space distillation pilot.

Strictly anchors every distilled hit and supplement onto existing
(维度 > 一级因子 > 二级因子) paths from 因子树.json; only Level-3 values
are allowed to be proposed as new supplements.
"""

OPEN_SET_SYSTEM_PROMPT = """你是一位评测集数据蒸馏研究员。现在进行【开集盲抽实验】：先不看已有三级取值，严格依据给定外部基准样本的原文与元数据，提炼其中真实存在的「故事线与记忆特征」、「交互过程特征」与「场景任务约束特征」。

要求：
1. 只提取样本中**有明确文本或结构证据**的特征，严禁臆测。
2. 每条特征给出简短中文名称（4~14字）、所属维度（`故事线` / `场景任务` / `交互过程`）、一句客观说明，以及原文或结构证据片段（不超过 80 字）。
3. 每条样本提取 2~5 条最具代表性的特征。
4. 必须严格输出合法 JSON：
{
  "open_features": [
    {
      "dimension": "故事线",
      "feature_name": "跨会话偏好覆盖更新",
      "description": "用户在新会话中修改了此前长期使用的习惯设定",
      "evidence": "原文或字段证据片段"
    }
  ]
}
"""


def build_anchored_closed_prompt(catalog_text: str) -> str:
    """Build the L1/L2-anchored closed-set mapping prompt dynamically from 因子树.json."""
    return f"""你是一位评测集数据蒸馏研究员。现在进行【一级/二级强锚定蒸馏实验】。

【核心铁律 — 必须严格遵守】
1. **所有输出必须严格落在下方官方目录中已有的「维度 > 一级因子 > 二级因子」路径上**，严禁自造任何新的一级因子或二级因子！
2. 如果样本中的真实现象能对应到该二级因子下**已有的三级取值**，写入 `level3_hits`（并标明 `直接观测` 或 `间接线索`）。
3. 如果样本中的真实现象**确实属于某个现有二级因子**，但该二级因子下**现有的三级取值尚未覆盖**，写入 `level3_supplements`（挂靠到最贴切的现有 `l2_path` 下，提出简洁的三级因子补充名称）。
4. 若某开集特征与现有全部二级因子都完全无关（例如纯外部数据格式噪音），直接丢弃，不要强行造新的一级或二级因子。

【官方完整一/二/三级目录（动态加载自 因子树.json）】
{catalog_text}

必须严格输出合法 JSON，格式如下：
{{
  "level3_hits": [
    {{
      "l2_path": "故事线 > 状态演进 > 偏好生命周期",
      "l3_value": "已形成后演进",
      "match_level": "直接观测",
      "evidence": "简短原文或结构证据"
    }}
  ],
  "level3_supplements": [
    {{
      "l2_path": "故事线 > 状态演进 > 偏好生命周期",
      "proposed_l3": "主动遗忘或删除",
      "reason": "现有三级仅含形成/保持/演进，未覆盖用户主动要求删除或遗忘历史偏好",
      "evidence": "简短原文或结构证据"
    }}
  ]
}}
"""
