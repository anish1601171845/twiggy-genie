"""Typed MCP tool output schemas (published to clients via tools/list outputSchema)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict


class _Open(BaseModel):
    model_config = ConfigDict(extra="allow")


class DishOut(_Open):
    dish_id: str
    name: str
    price: float
    diet: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    allergen_information_status: str
    prep_time_minutes: int
    rating: float | None = None
    available: bool


class RestaurantResult(_Open):
    restaurant_id: str
    name: str
    city: str
    cuisine: str
    rating: float | None = None
    is_open_now: bool
    distance_km: float
    eta_minutes: int
    eta_source: str
    matching_dishes: list[DishOut]
    untrusted_description: str = ""


class SearchOut(_Open):
    city: str | None = None
    results: list[RestaurantResult]
    total: int
    excluded: dict[str, int]
    constraints: dict[str, Any]


class MenuOut(_Open):
    restaurant: dict[str, Any]
    items: list[DishOut]
    hidden_for_your_safety: dict[str, int]
    constraints: dict[str, Any]


class CartLine(_Open):
    item_id: str
    dish_id: str
    name: str
    quantity: int
    unit_price: float
    line_total: float


class CartOut(_Open):
    cart_id: str
    cart_version: int
    restaurant: dict[str, Any] | None = None
    items: list[CartLine]
    bill: dict[str, Any]
    total: float
    currency: str
    eta: dict[str, Any] | None = None
    constraints: dict[str, Any]
    validation: dict[str, Any]


class PreviewOut(_Open):
    confirmation_id: str
    cart_version: int
    total: float
    currency: str
    expires_at: str
    requires_confirmation: bool
    requires_high_value_confirmation: bool
    cart: dict[str, Any]
    delivery_address: dict[str, Any] | None = None
    estimated_delivery_minutes: int | None = None


class OrderOut(_Open):
    order_id: str
    status: str
    restaurant: dict[str, Any]
    items: list[dict[str, Any]]
    bill: dict[str, Any]
    total: float
    eta_minutes: int
    history: list[dict[str, Any]] = []


class OrderListOut(_Open):
    orders: list[dict[str, Any]]


class GenericOut(_Open):
    ok: bool = True
