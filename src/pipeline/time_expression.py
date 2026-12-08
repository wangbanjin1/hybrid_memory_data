"""Configurable time-window expression styles, rendering helpers, and regex guards."""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)

TIME_EXPR_STYLES: tuple[str, ...] = (
    "colloquial_cn_clock",
    "digital_24h_range",
    "start_plus_duration",
    "relative_lead_plus_duration",
)
ALLOWED_TIME_EXPR_STYLES: set[str] = set(TIME_EXPR_STYLES)

TIME_EXPR_STYLE_CN: dict[str, str] = {
    "colloquial_cn_clock": "中文口语钟点起止",
    "digital_24h_range": "24小时数字起止",
    "start_plus_duration": "开始时刻+持续时长",
    "relative_lead_plus_duration": "相对此刻偏移+时长",
}

TIME_STYLE_TAG_PREFIX = "time_style:"

DIGITAL_CLOCK_RE = re.compile(r"(?<!\d)(?:[01]?\d|2[0-3])[:：][0-5]\d(?!\d)")
CN_CLOCK_POINT_RE = re.compile(
    r"(?:"
    r"(?:早上|清晨|上午|中午|下午|傍晚|晚上|深夜|夜里|凌晨|今晚|今早|今午|明早|明晚)\s*(?:[零一二两三四五六七八九十]+|\d{1,2})点"
    r"|(?<=[到至从])\s*一点(?![个半些儿])"
    r"|(?:[二两三四五六七八九十]|十[一二]?|2[0-3]|1\d|[2-9])点(?:半|整|一刻|三刻|\d{1,2}分?|[一二三四五]?十[一二三四五六七八九]?分?)?"
    r"|(?:[零一二两三四五六七八九十]+|\d{1,2})点(?:半|整|一刻|三刻|[一二三四五]十?[一二三四五六七八九]?分|\d{1,2}分|钟)"
    r")"
)
DURATION_SPAN_RE = re.compile(
    r"(?:"
    r"(?:\d+(?:\.\d+)?|[一二两三四五六七八九十]+(?:个多?半?|半)?|半个?多?)\s*(?:小时|钟头|分钟|刻钟)"
    r"|\d+\s*分(?![钟点])"
    r")"
)
REL_LEAD_SPAN_RE = re.compile(
    r"(?:\d+(?:\.\d+)?|[一二两三四五六七八九十]+(?:个多?半?|半)?|半个?多?)"
    r"\s*(?:小时|钟头|分钟|刻钟)\s*(?:左右|大概|多)?\s*(?:后|之后|以后)"
)
RANGE_TO_CLOCK_RE = re.compile(
    r"(?:到|至)\s*(?:[今明]?[早上午下晚凌夜]+)?\s*(?:(?:[零一二两三四五六七八九十]+|\d{1,2})点|\d{1,2}[:：]\d{2})"
)

_CN_DIGITS = ("零", "一", "二", "三", "四", "五", "六", "七", "八", "九")


def _cn_num(val: int, for_hour_or_qty: bool = False) -> str:
    if val == 2 and for_hour_or_qty:
        return "两"
    if val < 10:
        return _CN_DIGITS[val]
    if val == 10:
        return "十"
    if val < 20:
        return f"十{_CN_DIGITS[val % 10]}"
    tens, ones = divmod(val, 10)
    return f"{_CN_DIGITS[tens]}十{_CN_DIGITS[ones] if ones else ''}"


def _day_period_prefix(day_word: str, hour: int) -> str:
    if day_word == "明天":
        if hour < 6:
            return "明天凌晨"
        if hour < 12:
            return "明早" if hour < 9 else "明天上午"
        if hour < 14:
            return "明天中午"
        if hour < 18:
            return "明天下午"
        return "明晚"
    if hour < 6:
        return "今天凌晨"
    if hour < 9:
        return "今早"
    if hour < 12:
        return "今天上午"
    if hour < 14:
        return "今天中午"
    if hour < 18:
        return "今天下午"
    return "今晚"


def format_cn_clock(hh_mm: str, *, include_period: bool = False, day_word: str = "今天") -> str:
    """Convert HH:MM into colloquial Chinese clock phrasing (e.g. 七点半 / 今晚七点半)."""
    hh_s, mm_s = hh_mm.split(":", 1)
    hh, mm = int(hh_s), int(mm_s)
    hour_12 = hh % 12 or 12
    hour_txt = _cn_num(hour_12, for_hour_or_qty=(hour_12 == 2))
    if hh == 0:
        hour_txt = "十二" if mm > 0 else "零"
    if mm == 0:
        core = f"{hour_txt}点"
    elif mm == 30:
        core = f"{hour_txt}点半"
    elif mm == 15:
        core = f"{hour_txt}点十五"
    elif mm == 45:
        core = f"{hour_txt}点四十五"
    else:
        core = f"{hour_txt}点{mm:02d}分" if mm < 10 else f"{hour_txt}点{_cn_num(mm)}"
    return f"{_day_period_prefix(day_word, hh)}{core}" if include_period else core


def format_cn_duration(minutes: int) -> str:
    """Convert integer minutes into natural Chinese duration expression."""
    mins = max(1, int(minutes))
    if mins == 30:
        return "半小时"
    if mins % 60 == 0:
        hrs = mins // 60
        return f"{_cn_num(hrs, for_hour_or_qty=True)}小时" if hrs >= 2 else "一小时"
    if mins % 60 == 30 and mins < 240:
        hrs = mins // 60
        return f"{_cn_num(hrs, for_hour_or_qty=True)}个半小时" if hrs >= 2 else "一个半小时"
    return f"{mins}分钟"


def _compute_window_minutes(
    q_dt: datetime,
    target_date_str: str,
    start_time: str,
    end_time: str,
) -> tuple[int, int]:
    start_dt = datetime.strptime(f"{target_date_str} {start_time}", "%Y-%m-%d %H:%M")
    end_dt = datetime.strptime(f"{target_date_str} {end_time}", "%Y-%m-%d %H:%M")
    if end_dt <= start_dt:
        end_dt += timedelta(days=1)
    dur_min = int(round((end_dt - start_dt).total_seconds() / 60))
    lead_min = int(round((start_dt - q_dt).total_seconds() / 60))
    return lead_min, max(1, dur_min)


def task_supports_time_style(task: dict[str, Any]) -> bool:
    """Task-allocator pre-check: whether a planned task expresses a concrete clock window in Turn 1."""
    if task.get("input_modality") != "natural_language":
        return False
    if str(task.get("expected_interaction_mode") or "") in ("I1.4", "I1.5"):
        return False
    if str(task.get("primitive") or "") in (
        "f2_periodic_schedule_restore",
        "f1_ambiguous_or_unexecuted_ref",
    ):
        return False
    if str(task.get("subtype_id") or "") in (
        "F1_POS_QUALITY_FILTER",
        "F1_POS_TIME_SHIFT",
        "F3_POS_EXP_HOLIDAY_POSTPONE",
        "F3_NEG_EXP_HOLIDAY_POSTPONE",
        "E4_POS_EXP_HOLIDAY_POSTPONE",
        "E4_NEG_EXP_HOLIDAY_POSTPONE",
        "F3_POS_EXP_ROADSHOW_SHORT",
        "F3_NEG_EXP_ROADSHOW_SHORT",
        "E4_POS_EXP_ROADSHOW_SHORT",
        "E4_NEG_EXP_ROADSHOW_SHORT",
    ):
        return False
    return True


def eligible_for_time_style(
    modality: str,
    gold_intent: dict[str, Any] | None,
    explicit_slots: dict[str, Any],
) -> bool:
    """Return True when a probe expresses a concrete target start/end clock in explicit_slots."""
    if modality != "natural_language":
        return False
    if not isinstance(gold_intent, dict) or not gold_intent.get("start_time") or not gold_intent.get("end_time"):
        return False
    if not (explicit_slots.get("start_time") and explicit_slots.get("end_time")):
        return False
    if explicit_slots.get("forbid_explicit_clock") or explicit_slots.get("ambiguous_same_day_note"):
        return False
    if explicit_slots.get("use_periodic_time_phrase"):
        return False
    if explicit_slots.get("procedural_exp_id") in ("EXP_HOLIDAY_POSTPONE", "EXP_FORMAL_ROADSHOW_FILTER_SHORT"):
        return False
    if explicit_slots.get("f1_subtype") == "F1_POS_QUALITY_FILTER":
        return False
    if explicit_slots.get("multi_intent_relation") == "independent_non_concurrent":
        return False
    return True


def _build_style_instruction(
    style: str,
    day_word: str,
    start_cn: str,
    end_cn: str,
    dur_cn: str,
    lead_cn: str,
    start_time: str,
    end_time: str,
) -> str:
    if style == "colloquial_cn_clock":
        return (
            f"必须使用中文口语钟点表达起止时间（如「{day_word} {start_cn}到{end_cn}」），"
            "严禁使用 19:30 这类带冒号的 24 小时数字时刻。"
        )
    if style == "digital_24h_range":
        return (
            f"必须明确写出 24 小时制数字起止时刻（如「{day_word} {start_time} 到 {end_time}」），"
            "保持起止时间精确一致。"
        )
    if style == "start_plus_duration":
        return (
            f"只允许给出开始时刻（可用「{start_cn}」或「{start_time}」）与持续时长「{dur_cn}」"
            "（如「七点半开始看一个半小时」），严禁在用户话里直接写出结束时刻！"
        )
    return (
        f"只能用相对此刻偏移 + 持续时长表达（如「大约{lead_cn}后开始，需要{dur_cn}」），"
        "严禁出现任何具体钟点或带冒号时刻（如七点半、19:30、九点）。"
    )


def apply_time_expression_style(
    requested_style: str | None,
    explicit_slots: dict[str, Any],
    q_dt: datetime,
    target_date_str: str,
    start_time: str,
    end_time: str,
    day_word: str,
) -> tuple[str, dict[str, Any]]:
    """Resolve final time style (with relative-lead eligibility fallback) and annotate explicit_slots."""
    lead_min, dur_min = _compute_window_minutes(q_dt, target_date_str, start_time, end_time)
    resolved = requested_style if requested_style in ALLOWED_TIME_EXPR_STYLES else "colloquial_cn_clock"
    if resolved == "relative_lead_plus_duration" and (day_word != "今天" or not (15 <= lead_min <= 180)):
        resolved = "start_plus_duration"

    updated = dict(explicit_slots)
    start_cn = format_cn_clock(start_time, include_period=False, day_word=day_word)
    end_cn = format_cn_clock(end_time, include_period=False, day_word=day_word)
    dur_cn = format_cn_duration(dur_min)
    lead_cn = format_cn_duration(max(1, lead_min))

    updated["time_expr_style"] = resolved
    updated["time_expr_style_cn"] = TIME_EXPR_STYLE_CN[resolved]
    updated["duration_min"] = dur_min
    updated["duration_cn"] = dur_cn

    if resolved == "colloquial_cn_clock":
        updated["start_clock_cn"] = format_cn_clock(start_time, include_period=True, day_word=day_word)
        updated["end_clock_cn"] = end_cn
    elif resolved == "start_plus_duration":
        updated["start_clock_cn"] = format_cn_clock(start_time, include_period=True, day_word=day_word)
        updated.pop("end_time", None)
    elif resolved == "relative_lead_plus_duration":
        updated["relative_lead_min"] = lead_min
        updated["relative_lead_cn"] = lead_cn
        updated.pop("start_time", None)
        updated.pop("end_time", None)

    updated["time_expr_instruction"] = _build_style_instruction(
        resolved, day_word, start_cn, end_cn, dur_cn, lead_cn, start_time, end_time
    )
    return resolved, updated


def format_dry_run_time_window(ex: dict[str, Any], dw: str, st: str, et: str) -> str:
    """Render deterministic Chinese time phrasing for --dry-run according to explicit_slots.time_expr_style."""
    style = ex.get("time_expr_style")
    start_val = ex.get("start_time") or st
    end_val = ex.get("end_time") or et
    if style == "colloquial_cn_clock":
        s_cn = ex.get("start_clock_cn") or format_cn_clock(start_val, include_period=True, day_word=dw)
        e_cn = ex.get("end_clock_cn") or format_cn_clock(end_val, include_period=False, day_word=dw)
        return f"{s_cn}到{e_cn}"
    if style == "digital_24h_range":
        return f"{dw} {start_val} 到 {end_val}"
    if style == "start_plus_duration":
        s_cn = ex.get("start_clock_cn") or format_cn_clock(start_val, include_period=True, day_word=dw)
        d_cn = ex.get("duration_cn") or format_cn_duration(int(ex.get("duration_min") or 60))
        return f"{s_cn}开始用{d_cn}"
    if style == "relative_lead_plus_duration":
        l_cn = ex.get("relative_lead_cn") or format_cn_duration(int(ex.get("relative_lead_min") or 45))
        d_cn = ex.get("duration_cn") or format_cn_duration(int(ex.get("duration_min") or 60))
        return f"{dw}大约{l_cn}后开始，要用{d_cn}"
    return f"{dw} {start_val} 到 {end_val}"


def _clock_tokens_for_check(hh_mm: str) -> tuple[re.Pattern[str], re.Pattern[str]]:
    hh_s, mm_s = hh_mm.split(":", 1)
    hh, mm = int(hh_s), int(mm_s)
    dig_pat = re.compile(rf"(?<!\d)0?{hh}[:：]{mm:02d}(?!\d)")
    cn_core = re.escape(format_cn_clock(hh_mm, include_period=False))
    cn_pat = re.compile(rf"(?<![\d一二三四五六七八九十]){cn_core}")
    return dig_pat, cn_pat


def validate_time_expression_style(
    text: str,
    style: str | None,
    explicit_slots: dict[str, Any] | None = None,
    *,
    gold_intent: dict[str, Any] | None = None,
) -> list[str]:
    """Validate that generated user turn adheres to its assigned time_expr_style."""
    if not style or style not in ALLOWED_TIME_EXPR_STYLES:
        return []
    reasons: list[str] = []
    dig_matches = DIGITAL_CLOCK_RE.findall(text)
    cn_matches = CN_CLOCK_POINT_RE.findall(text)
    dur_matches = DURATION_SPAN_RE.findall(text)

    if style == "colloquial_cn_clock":
        if dig_matches:
            reasons.append("TIME_STYLE_DIGITAL_IN_COLLOQUIAL")
        if len(cn_matches) < 2:
            reasons.append("TIME_STYLE_MISSING_CN_CLOCK")
    elif style == "digital_24h_range":
        if len(dig_matches) < 2:
            reasons.append("TIME_STYLE_MISSING_DIGITAL_RANGE")
    elif style == "start_plus_duration":
        if not (dig_matches or cn_matches) or not dur_matches:
            reasons.append("TIME_STYLE_MISSING_START_OR_DURATION")
        end_hint = (gold_intent or {}).get("end_time")
        leaked = bool(RANGE_TO_CLOCK_RE.search(text))
        if not leaked and isinstance(end_hint, str) and ":" in end_hint:
            d_pat, c_pat = _clock_tokens_for_check(end_hint)
            leaked = bool(d_pat.search(text) or c_pat.search(text))
        if leaked:
            reasons.append("TIME_STYLE_LEAKED_END_CLOCK")
    elif style == "relative_lead_plus_duration":
        if dig_matches or cn_matches:
            reasons.append("TIME_STYLE_EXPLICIT_CLOCK_IN_RELATIVE")
        lead_match = REL_LEAD_SPAN_RE.search(text)
        if not lead_match or len(dur_matches) < 2:
            reasons.append("TIME_STYLE_MISSING_RELATIVE_LEAD_OR_DURATION")

    if reasons:
        logger.debug("Time style %s check failed (%s): %s", style, ",".join(reasons), text[:100])
    return reasons
