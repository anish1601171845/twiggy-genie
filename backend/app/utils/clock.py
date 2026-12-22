"""Time helpers. Restaurant hours are Asia/Kolkata; storage is UTC."""
from __future__ import annotations

from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from app.config import get_settings

IST = ZoneInfo("Asia/Kolkata")


def now_utc() -> datetime:
    return datetime.now(UTC)


def local_time_now() -> time:
    """Current Asia/Kolkata wall-clock time, or DEMO_CLOCK override for reproducible evals."""
    override = get_settings().demo_clock.strip()
    if override:
        h, m = override.split(":")
        return time(int(h), int(m))
    return datetime.now(IST).time().replace(second=0, microsecond=0)


def parse_hhmm(value: str) -> time:
    h, m = value.strip().split(":")
    return time(int(h) % 24, int(m))


def is_within_hours(opening: str, closing: str, at: time) -> bool:
    """Handles overnight windows such as 18:00-02:00."""
    o, c = parse_hhmm(opening), parse_hhmm(closing)
    if o == c:
        return True  # 24h
    if o < c:
        return o <= at < c
    return at >= o or at < c


def meal_slot(at: time) -> str:
    h = at.hour
    if 6 <= h < 11:
        return "breakfast"
    if 11 <= h < 16:
        return "lunch"
    if 16 <= h < 19:
        return "snacks"
    if 19 <= h < 23:
        return "dinner"
    return "late_night"
