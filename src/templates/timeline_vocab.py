"""Static vocabularies and bounds for Step 3 timeline planning."""

from __future__ import annotations

TIME_SPAN_DAYS: dict[str, int] = {
    "2 周": 14,
    "1 月": 30,
    "3 月": 90,
    "6 月": 180,
}

EVENT_SCALE_BOUNDS: dict[str, tuple[int, int]] = {
    "[10, 15]": (10, 15),
    "[16, 22]": (16, 22),
    "[30, 60]": (30, 60),
}

NOISE_RATIO_MAP: dict[str, float] = {
    "<20%": 0.15,
    "20%~50%": 0.30,
    ">50%": 0.55,
}

CARRIER_TICKET_RATIO: dict[str, float] = {
    "100:0": 1.0,
    "75:25": 0.75,
    "50:50": 0.50,
    "25:75": 0.25,
    "0:100": 0.0,
}

# Normal vs noise ticket durations (L2-4.2 / L2-15)
NORMAL_DURATION_RANGE_MIN: tuple[int, int] = (15, 180)
NOISE_DURATION_RANGE_MIN: tuple[int, int] = (1, 8)
