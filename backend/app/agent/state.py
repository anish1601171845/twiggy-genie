"""Typed Genie conversation state (persisted per conversation in conversation_sessions.state)."""
from __future__ import annotations

from typing import Any, TypedDict


class PendingConfirmation(TypedDict, total=False):
    confirmation_id: str
    expires_at: str
    total: float
    cart_version: int
    requires_high_value: bool
    high_value_prompted: bool


class GenieState(TypedDict, total=False):
    user_id: str
    conversation_id: str
    messages: list[dict[str, Any]]           # recent turns (bounded) for context
    user_message: str
    turn_source: str                          # "user_message" | "user_button"
    ui_action: str | None
    ui_confirmation_id: str | None
    current_intent: str
    parsed: dict[str, Any]
    language: str
    city: str | None
    address: str | None
    diet: str | None                          # request-level (can only tighten profile)
    excluded_allergens: list[str]             # request-level additions (profile always applies)
    budget: float | None
    max_eta_minutes: int | None
    spice: str | None
    cuisine: str | None
    dish_query: str | None
    selected_restaurant_id: str | None
    selected_dish_ids: list[str]
    last_dish_id: str | None
    last_dish_spice: int | None
    cart_version: int | None
    pending: PendingConfirmation | None
    awaiting_confirmation: bool
    awaiting_high_value_confirmation: bool
    last_order_id: str | None
    tool_calls: int
    errors: list[dict[str, Any]]
    reply: str
    cards: list[dict[str, Any]]
    last_options: list[dict[str, Any]]       # dishes last offered, for "the second one"
    llm_usage: dict[str, Any]


PERSISTED_KEYS = (
    "language", "city", "diet", "excluded_allergens", "budget", "max_eta_minutes", "spice", "cuisine", "dish_query",
    "selected_restaurant_id", "selected_dish_ids", "last_dish_id", "last_dish_spice", "cart_version", "pending",
    "awaiting_confirmation", "awaiting_high_value_confirmation", "last_order_id", "messages", "last_options",
)
