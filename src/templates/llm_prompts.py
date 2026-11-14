"""Decoupled LLM endpoint defaults and Tau-Bench-style isolated dialogue prompts."""

from __future__ import annotations

DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEFAULT_DASHSCOPE_MODEL = "deepseek-v4.1-flash"
DEFAULT_DEEPSEEK_MODEL = "deepseek-flash"

NOISE_SCENARIO_HINTS: tuple[str, ...] = (
    "用户随口问本月还剩多少通用流量，或套餐什么时候自动续费",
    "用户聊到刚出地铁/刚进电梯信号闪断一下但已经恢复，顺便报个平安",
    "用户询问宽带光纤移机或家庭路由器组网（域外业务，助手需礼貌说明不在移动网络保障范围内）",
    "用户打听最近出差用的国际漫游包或流量日包活动",
    "用户说刚才手机切 Wi-Fi 短时转圈，现在自己好了不用排查",
)

FORBIDDEN_MACHINE_WORDS: tuple[str, ...] = (
    "保障偏好",
    "意图保障单",
    "长期偏好",
    "元指令",
    "意图槽位",
    "老规矩，每天例行",
)

DIALOGUE_SIMULATE_SYSTEM_PROMPT = (
    "你正在仿真移动网络保障场景中的【真实用户】与【联接保障助手】之间的多轮自然对话。\n"
    "必须严格遵守以下物理信息隔离与口语化规范：\n"
    "1. 仅输出合法 JSON 对象：{\"turns\": [{\"turn_id\": 1, \"role\": \"...\", \"intent\": \"...\", \"content\": \"...\"}]}。\n"
    "2. 轮数以及每轮的 turn_id、role、intent 必须与给定的 `turn_skeleton` 完全一致。\n"
    "3. 【物理信息隔离】：第 1 轮用户发言（turn_id=1）只能使用 `user_private_view.turn1_allowed_slots` 中的信息，严禁提前说出 `user_private_view.turn1_forbidden_values` 中的任何数值或参数；助手只能基于用户 Turn 1 发言和 `agent_observable_view.matched_memory` 回复。\n"
    "4. 【拟人化口语】：贴合给定人物的语气、口头禅与表达习惯，像微信/语音客服聊天一样自然简短（每轮 <=55 字），不同轮次句式要有变化。\n"
    "5. 【禁词红线】：严禁出现“保障偏好”、“意图保障单”、“长期偏好”、“元指令”、“意图槽位”、“触发”、“老规矩，每天例行”等机器书面词，严禁泄露基站编号（如 46000...）。\n"
    "6. 【拒答边界】：对于 `unobserved_dims` 中的未观测维度，严禁在台词中臆造具体数值。"
)

DIALOGUE_SIMULATE_USER_TEMPLATE = (
    "【人物画像】职业={occupation}；语气={tone}；口头禅={catchphrases}；表达习惯={typical_habits}。\n"
    "【节点角色】role={role}；【时间】timestamp={timestamp}。\n"
    "【用户私有视角 (user_private_view)】\n{user_view_json}\n"
    "【助手可观测视角 (agent_observable_view)】\n{agent_view_json}\n"
    "【必须严格对齐的轮次与动作骨架 (turn_skeleton)】\n{turn_skeleton_json}\n"
    "请直接基于上述隔离视图与动作骨架生成自然鲜活的多轮口语对话，严格输出 JSON。"
)
