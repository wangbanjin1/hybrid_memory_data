"""Dialogue utterance templates for Step 4 dual-track rendering."""

from __future__ import annotations

EVIDENCE_TEMPLATES: list[tuple[str, str]] = [
    ("我在{venue}用{app_alias}的时候老是{sensory}，帮我优先保障一下。", "好的，已记录您在{venue}使用{app_alias}的保障偏好，正在为您优化链路。"),
    ("平时晚上在{venue}看{app_alias}比较多，希望流畅一点别卡。", "明白，已为您登记{venue}时段对{app_alias}的流畅度偏好。"),
]

REINFORCE_TEMPLATES: list[tuple[str, str, str, str]] = [
    (
        "我还是在{venue}这边用{app_alias}，有点{sensory}。",
        "收到，请问您是继续按此前{venue}的{app_alias}保障偏好（目标时延{target}）执行吗？",
        "对，就按原来的习惯来。",
        "好的，已按您确认的习惯为您持续保障，祝您使用愉快。",
    ),
]

BRANCH_TEMPLATES: list[tuple[str, str]] = [
    ("这几天因为{trigger}，我临时需要把{app_alias}的保障优先级调高。", "了解，已为您建立{trigger}期间的临时优先保障规则。"),
]

CORRECTION_TEMPLATES: list[tuple[str, str]] = [
    ("之前那个{trigger}的临时规则不用了，帮我恢复成平时在{venue}的习惯吧。", "好的，已将临时规则置为过期，恢复您平时的{venue}保障配置。"),
    ("以后用{app_alias}的时候把目标时延再压低一点，至少要 50ms 以内。", "明白，已将您的目标时延偏好更新为 <=50ms。"),
]

NOISE_TEMPLATES: list[tuple[str, str]] = [
    ("今天天气真不错，随便问一句你们客服几点下班？", "您好，我们提供 7×24 小时在线支持，有需要随时联系。"),
    ("刚才网络突然卡了一下，不过现在已经自己好了。", "好的，如有持续异常随时告诉我，我会为您排查。"),
]
