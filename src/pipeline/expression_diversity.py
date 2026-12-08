"""Multi-dimensional user utterance expression styles beyond time: speech acts, habit phrases, and app references."""

from __future__ import annotations

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

SPEECH_ACT_STYLES: tuple[str, ...] = (
    "direct_command",
    "polite_consult",
    "context_complaint_lead",
    "concise_shorthand",
)
ALLOWED_SPEECH_ACT_STYLES: set[str] = set(SPEECH_ACT_STYLES)

SPEECH_ACT_STYLE_CN: dict[str, str] = {
    "direct_command": "直接指令式",
    "polite_consult": "礼貌询问协商式",
    "context_complaint_lead": "场景铺垫引出式",
    "concise_shorthand": "简短快节奏口令式",
}

SPEECH_ACT_TAG_PREFIX = "speech_act:"
APP_REF_TAG_PREFIX = "app_ref:"
HABIT_PHRASE_TAG_PREFIX = "habit_phrase:"
KQI_STYLE_TAG_PREFIX = "kqi_style:"

KQI_EXPR_STYLES: tuple[str, ...] = (
    "numeric_standard",
    "colloquial_units",
    "experience_first",
)
ALLOWED_KQI_EXPR_STYLES: set[str] = set(KQI_EXPR_STYLES)
KQI_EXPR_STYLE_CN: dict[str, str] = {
    "numeric_standard": "标准参数规格",
    "colloquial_units": "口语简写单位",
    "experience_first": "体验效果带出指标",
}

DEFAULT_HABIT_PHRASES: tuple[str, ...] = (
    "老样子就行",
    "按平时那套",
    "照旧来",
    "老规矩",
    "之前那档就行",
    "按之前的来",
    "老习惯",
    "参考老习惯",
)


def extract_habit_phrases(cfg: dict[str, Any] | None) -> tuple[str, ...]:
    """Load configured habit-reference phrases from persona_catalog without hardcoding a single phrase."""
    if not isinstance(cfg, dict):
        return DEFAULT_HABIT_PHRASES
    catalog = cfg.get("persona_catalog") or {}
    pool = catalog.get("personalized_expression_pool") or []
    for item in pool:
        if isinstance(item, dict) and item.get("id") == "expr_habit_phrases" and item.get("enabled", True):
            phrases = [str(x).strip() for x in (item.get("expressions") or []) if str(x).strip()]
            if phrases:
                return tuple(phrases)
    return DEFAULT_HABIT_PHRASES


def task_supports_speech_act(task: dict[str, Any]) -> bool:
    """Return True when a task accepts systematic speech-act phrasing control in Turn 1."""
    if task.get("input_modality") != "natural_language":
        return False
    if str(task.get("expected_interaction_mode") or "") in ("I1.4", "I1.5", "I2.9"):
        return False
    return True


def _speech_act_instruction(style: str, is_periodic_or_habit: bool) -> str:
    if style == "polite_consult":
        return "使用礼貌询问或协商口吻发起诉求（如「请问……方便帮我开一下吗 / 麻烦帮忙保一下……行吗」），避免生硬命令词。"
    if style == "context_complaint_lead":
        return "先简短带出使用情境或对网络波动的顾虑（如「待会有场重要事，最怕途中转圈掉线」），再自然引出保障诉求。"
    if style == "concise_shorthand":
        tail = "保留核心应用、时间与习惯说法，干脆收尾" if is_periodic_or_habit else "保留核心槽位但口语极简干脆"
        return f"使用快节奏、极简短句表达诉求（如「…… 安排上 / 帮保一下」），{tail}，不要多余寒暄。"
    return "使用清晰、直接的功能请求句式表达核心诉求（如「帮我预约…… / 给我开一下……保障」）。"


def apply_speech_act_style(
    requested_style: str | None,
    explicit_slots: dict[str, Any],
    mode: str,
) -> tuple[str | None, dict[str, Any]]:
    """Attach controlled speech-act phrasing style to natural-language explicit_slots."""
    if mode in ("I1.4", "I1.5", "I2.9") or explicit_slots.get("indirect_pragmatic_hint"):
        return None, explicit_slots
    resolved = requested_style if requested_style in ALLOWED_SPEECH_ACT_STYLES else "direct_command"
    updated = dict(explicit_slots)
    is_habit = bool(updated.get("use_habit_phrase") or updated.get("use_periodic_time_phrase"))
    updated["speech_act_style"] = resolved
    updated["speech_act_style_cn"] = SPEECH_ACT_STYLE_CN[resolved]
    updated["speech_act_instruction"] = _speech_act_instruction(resolved, is_habit)
    return resolved, updated


def pick_rotated_habit_phrase(
    phrases: tuple[str, ...],
    index_hint: int,
    *,
    is_recent_evening: bool = False,
) -> str:
    """Pick one configured habit phrase deterministically so all phrases rotate evenly across a batch."""
    pool = phrases or DEFAULT_HABIT_PHRASES
    phrase = pool[index_hint % len(pool)]
    if is_recent_evening and not any(k in phrase for k in ("晚上", "之前", "最近")):
        return f"按之前晚上的{phrase}"
    return phrase


def task_supports_kqi_style(task: dict[str, Any]) -> bool:
    """Return True when a task explicitly states concrete KQI thresholds in Turn 1."""
    if task.get("input_modality") != "natural_language":
        return False
    if str(task.get("expected_interaction_mode") or "") in ("I1.3", "I1.4", "I1.5", "I2.1", "I2.2", "I2.9"):
        return False
    return str(task.get("primitive") or "") in (
        "i1_exact_and_concurrent_parse",
        "i1_negation_protect_and_tradeoff",
        "m3_irrelevant_frr_nir_guard",
        "i3_mos_negotiate_and_multiturn_revise",
        "f3_procedural_clarify_and_route",
        "f3_forbidden_boundary_no_overapply",
        "e4_stage_gain_generalize",
        "e4_stage_gain_counterexample",
    )


def apply_kqi_expr_style(
    requested_style: str | None,
    explicit_slots: dict[str, Any],
) -> tuple[str | None, dict[str, Any]]:
    """Attach KQI phrasing instruction when Turn 1 explicitly provides user_experience_req."""
    has_kqi = bool(
        explicit_slots.get("user_experience_req")
        or explicit_slots.get("initial_experience_req")
        or explicit_slots.get("over_requested_experience")
        or explicit_slots.get("intent_1")
    )
    if not has_kqi:
        return None, explicit_slots
    resolved = requested_style if requested_style in ALLOWED_KQI_EXPR_STYLES else "numeric_standard"
    updated = dict(explicit_slots)
    updated["kqi_expr_style"] = resolved
    updated["kqi_expr_style_cn"] = KQI_EXPR_STYLE_CN[resolved]
    if resolved == "colloquial_units":
        updated["kqi_expr_instruction"] = "KQI 规格采用口语简写单位表达（如「720p」「1080p蓝光」「50ms内」「1s内起播」）。"
    elif resolved == "experience_first":
        updated["kqi_expr_instruction"] = "先强调画面清晰流畅不卡顿的体感，再顺带点出对应量化底线（如「清晰不糊起码720P，延迟别超50毫秒」）。"
    else:
        updated["kqi_expr_instruction"] = "KQI 规格采用清晰标准的完整中文参数表述（如「720P高清，时延不超过50毫秒」）。"
    return resolved, updated


def format_dry_run_kqi_note(ux: dict[str, Any] | Any, kqi_style: str | None) -> str:
    """Format user_facing_kqi deterministically for --dry-run according to kqi_expr_style."""
    if not isinstance(ux, dict) or not ux:
        return ""
    raw = "、".join(str(v) for v in ux.values())
    if kqi_style == "colloquial_units":
        short = (
            raw.replace("高清", "")
            .replace("超清", "")
            .replace("4K超", "4K")
            .replace("时延不超过", "")
            .replace("抖动不超过", "抖动<=")
            .replace("毫秒", "ms")
            .replace("起播缓冲不超过", "起播<=")
        )
        return f"，{short}"
    if kqi_style == "experience_first":
        return f"，画面稳住别糊别卡，起码按{raw}"
    return f"，要求{raw}"


def format_dry_run_by_speech_act(core_clause: str, speech_act: str | None, *, allow_question: bool = True) -> str:
    """Wrap a dry-run core clause according to speech_act_style without altering slot tokens."""
    text = core_clause.strip().rstrip("。？！?!")
    if speech_act == "polite_consult" and allow_question:
        return f"请问一下，{text}，麻烦能帮忙安排吗？"
    if speech_act == "context_complaint_lead":
        return f"一会儿要用千万别卡顿掉链子，{text}。"
    if speech_act == "concise_shorthand":
        short = re.sub(r"^(?:帮我|请帮我|麻烦帮我)", "", text).strip()
        return f"{short}，直接安排上。"
    return f"{text}。"


def resolve_app_ref_tag(explicit_slots: dict[str, Any], modality: str) -> str | None:
    """Return canonical app reference coverage tag for a natural-language probe."""
    if modality != "natural_language":
        return None
    if explicit_slots.get("controlled_typo_surface"):
        return f"{APP_REF_TAG_PREFIX}typo_variant"
    if explicit_slots.get("app_mention") and not explicit_slots.get("app_cn"):
        return f"{APP_REF_TAG_PREFIX}personalized_alias"
    if explicit_slots.get("app_cn") or explicit_slots.get("add_app_cn") or explicit_slots.get("intent_1"):
        return f"{APP_REF_TAG_PREFIX}standard_name"
    return None


def validate_speech_act_style(text: str, style: str | None, *, modality: str = "natural_language") -> list[str]:
    """Soft/structural check ensuring concise_shorthand isn't overly verbose when requested."""
    if modality != "natural_language" or not style or style not in ALLOWED_SPEECH_ACT_STYLES:
        return []
    if style == "concise_shorthand" and len((text or "").strip()) > 130:
        return ["SPEECH_ACT_SHORTHAND_TOO_LONG"]
    return []
