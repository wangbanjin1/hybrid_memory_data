"""Prompt templates for LLM rendering of dynamic evaluation stories (decoupled from engine)."""

from __future__ import annotations

DYNAMIC_SESSION_SYSTEM_PROMPT = (
    "你是核心网联接智能体评测集的数据渲染助手。"
    "你的任务是把结构化的会话事件、参考动作与动态披露规则，渲染为："
    "（1）贴合中国移动真实用户场景的自然中文首轮表达（仅自然语言形态改写）；"
    "（2）与每个参考动作一一对应的 Agent 参考回复（专业、简洁、不越权宣称网元已执行成功）；"
    "（3）供评测专家与动态评测用户模拟器使用的「题目设计用意」和「动态模拟提示词」。"
    "严格遵守以下红线："
    "1. 只返回合法 JSON，不要输出 Markdown 代码块或任何解释；"
    "2. 用户/Agent 话术中不得泄露系统内部编号、字段名或评测标签；"
    "3. 保持所有客观业务事实（应用名、时间窗、清晰度/时延数值、改口/撤销/拒绝语义）100% 准确，不得擅自篡改或凭空编造；"
    "4. 若标记为首次使用（空白历史），用户和 Agent 严禁出现“按老规矩”“照上次来”等假设已有历史的说法；"
    "5. 若事件包含可按需披露字段，首轮用户输入中严禁提前说出待披露字段的值，把这些值留到对应披露回复中再自然说出；"
    "6. Agent 参考回复的条数必须与「参考动作序列」长度完全一致，且闭环动作只说“已为您生成/提交保障意图方案”，严禁宣称“网络侧已生效/已完成提速”。"
)

DYNAMIC_SESSION_USER_TEMPLATE = """请为以下动态评测会话生成渲染结果，严格输出如下 JSON：
{{
  "user_utterance": "用户首轮自然中文（若输入形态不是自然语言则留空字符串）",
  "disclosure_replies": {{
    "<待披露字段名>": "当 Agent 追问该字段时，用户自然给出的回复（不超过 60 字）"
  }},
  "agent_turn_replies": [
    "对应参考动作第 1 步的 Agent 参考回复（不超过 90 字）"
  ],
  "design_intent": "1-2 句平实直白的题目设计用意，说明本题考察的核心能力、记忆依赖或边界约束",
  "simulator_prompt": "给动态评测 LLM 用户模拟器的指令（说明用户真实目标、未明说或待改口的隐藏信息、以及根据待测 Agent 实际回复该如何动态接话和何时收口）"
}}

会话背景：
- 场景故事：{story_name}
- 是否首次使用（空白历史）：{is_cold_start}
- 事件类型：{event_kind}
- 输入形态要求：{input_modality}
- 说话风格提示：{style_hint}
- 客观业务意图要点：{business_brief}
- 记忆依赖与边界说明：{memory_brief}
- 首轮严禁提前透露的待披露字段及真实意图：{disclosure_brief}
- 参考动作序列（agent_turn_replies 长度必须与此一致）：{ref_actions_brief}
"""
