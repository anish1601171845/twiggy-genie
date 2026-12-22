"""Single source of truth for whether a dish may be offered/added/ordered for a user.

Used by search, menu, cart, preview and placement, for both REST and MCP.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import time

from app.errors import CommerceError
from app.guardrails import allergens as allergen_rules
from app.guardrails import diet as diet_rules
from app.guardrails.availability import restaurant_open
from app.models import Dish, Restaurant


@dataclass
class ActiveConstraints:
    """Constraints that apply right now. Stored restrictions are always included."""

    diet: str = "nonveg"
    allergens: list[str] = field(default_factory=list)
    budget_paise: int | None = None
    max_eta_minutes: int | None = None

    def tightened(self, diet: str | None = None, allergens: list[str] | None = None) -> ActiveConstraints:
        """Request-level constraints may only make things stricter."""
        nd = diet_rules.normalize_user_diet(diet) if diet else None
        extra, _ = allergen_rules.normalize_list(allergens or [])
        return ActiveConstraints(
            diet=diet_rules.stricter(self.diet, nd),
            allergens=sorted(set(self.allergens) | set(extra)),
            budget_paise=self.budget_paise,
            max_eta_minutes=self.max_eta_minutes,
        )

    def as_dict(self) -> dict:
        return {
            "diet": self.diet,
            "allergens": list(self.allergens),
            "budget_paise": self.budget_paise,
            "max_eta_minutes": self.max_eta_minutes,
        }


@dataclass
class Verdict:
    ok: bool
    code: str | None = None
    reason: str | None = None


def evaluate_dish(dish: Dish, restaurant: Restaurant, c: ActiveConstraints, at: time | None = None) -> Verdict:
    if not restaurant_open(restaurant, at):
        return Verdict(False, "RESTAURANT_CLOSED", "Restaurant is closed")
    if not dish.is_available:
        return Verdict(False, "DISH_UNAVAILABLE", "Dish unavailable")
    r = diet_rules.violation_reason(c.diet, dish.diet, dish.jain_friendly)
    if r:
        return Verdict(False, "DIET_VIOLATION", r)
    a = allergen_rules.check_dish(c.allergens, dish.allergens, dish.allergen_information_status, dish.diet)
    if not a.ok:
        return Verdict(False, a.code, a.reason)
    return Verdict(True)


def assert_dish_allowed(dish: Dish, restaurant: Restaurant, c: ActiveConstraints, at: time | None = None) -> None:
    v = evaluate_dish(dish, restaurant, c, at)
    if not v.ok:
        assert v.code is not None
        messages = {
            "DIET_VIOLATION": f"{dish.name} is not compatible with your {c.diet} diet ({v.reason}).",
            "ALLERGEN_VIOLATION": f"{dish.name} is blocked by your allergen restrictions ({v.reason}).",
            "ALLERGEN_INFORMATION_UNKNOWN": f"{dish.name} cannot be verified safe ({v.reason}).",
            "RESTAURANT_CLOSED": f"{restaurant.name} is closed right now.",
            "DISH_UNAVAILABLE": f"{dish.name} is currently unavailable.",
        }
        raise CommerceError(v.code, messages.get(v.code, v.reason or v.code),
                            {"dish_id": dish.id, "restaurant_id": restaurant.id, "reason": v.reason})
