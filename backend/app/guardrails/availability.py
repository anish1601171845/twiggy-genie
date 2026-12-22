"""Restaurant hours and dish availability."""
from __future__ import annotations

from datetime import time

from app.errors import CommerceError
from app.models import Dish, Restaurant
from app.utils.clock import is_within_hours, local_time_now


def restaurant_open(r: Restaurant, at: time | None = None) -> bool:
    if not r.is_open:
        return False
    return is_within_hours(r.opening_time, r.closing_time, at or local_time_now())


def assert_orderable(r: Restaurant, d: Dish | None = None, at: time | None = None) -> None:
    if not restaurant_open(r, at):
        raise CommerceError(
            "RESTAURANT_CLOSED",
            f"{r.name} is closed right now (hours {r.opening_time}-{r.closing_time} IST"
            + ("" if r.is_open else ", marked closed today") + ").",
            {"restaurant_id": r.id, "opening_time": r.opening_time, "closing_time": r.closing_time},
        )
    if d is not None and not d.is_available:
        raise CommerceError("DISH_UNAVAILABLE", f"{d.name} is currently unavailable.", {"dish_id": d.id})
