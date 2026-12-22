"""Order lifecycle state machine (pure, no I/O)."""
from __future__ import annotations

from datetime import datetime, timedelta

from app.config import get_settings

FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
TERMINAL = {"DELIVERED", "CANCELLED"}
CANCELLABLE = {"PLACED", "ACCEPTED", "PREPARING"}

MESSAGES = {
    "PLACED": "Order placed. Waiting for the restaurant to accept.",
    "ACCEPTED": "The restaurant accepted your order.",
    "PREPARING": "Your food is being prepared.",
    "OUT_FOR_DELIVERY": "A (simulated) delivery partner picked up your order.",
    "DELIVERED": "Delivered. Enjoy your meal!",
    "CANCELLED": "Order cancelled.",
}

DEMO_DELAYS = {"PLACED": 8, "ACCEPTED": 12, "PREPARING": 20, "OUT_FOR_DELIVERY": 20}


def next_status(current: str) -> str | None:
    if current in TERMINAL:
        return None
    i = FLOW.index(current)
    return FLOW[i + 1] if i + 1 < len(FLOW) else None


def is_legal(current: str, target: str) -> bool:
    if target == "CANCELLED":
        return current in CANCELLABLE
    return next_status(current) == target


def delay_seconds(status: str, eta: dict | None) -> int:
    mode = get_settings().order_simulation_mode
    if mode == "demo":
        return DEMO_DELAYS.get(status, 10)
    eta = eta or {}
    return {
        "PLACED": 60,
        "ACCEPTED": 60,
        "PREPARING": int(eta.get("prep_minutes", 15)) * 60,
        "OUT_FOR_DELIVERY": int(eta.get("travel_minutes", 15) + eta.get("handover_minutes", 3)) * 60,
    }.get(status, 60)


def schedule(status: str, now: datetime, eta: dict | None) -> datetime | None:
    if get_settings().order_simulation_mode == "off" or status in TERMINAL:
        return None
    return now + timedelta(seconds=delay_seconds(status, eta))
