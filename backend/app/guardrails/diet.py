"""Explicit diet compatibility matrix.

Dish diet classes come from the dataset ``veg_type`` (veg | egg | nonveg) plus ``jain_friendly``.
"""
from __future__ import annotations

USER_DIETS = ("veg", "jain", "eggetarian", "nonveg")

_DIET_ALIASES = {
    "veg": "veg", "vegetarian": "veg", "vegan": "veg", "pure veg": "veg", "pureveg": "veg",
    "jain": "jain",
    "egg": "eggetarian", "eggetarian": "eggetarian", "eggitarian": "eggetarian", "ovo": "eggetarian",
    "nonveg": "nonveg", "non-veg": "nonveg", "non veg": "nonveg", "nonvegetarian": "nonveg",
    "non-vegetarian": "nonveg", "any": "nonveg",
}

_DISH_ALIASES = {"veg": "veg", "vegetarian": "veg", "egg": "egg", "eggetarian": "egg",
                 "nonveg": "nonveg", "non-veg": "nonveg", "non_veg": "nonveg"}

# user diet -> allowed dish classes (jain additionally needs jain_friendly=True)
MATRIX: dict[str, frozenset[str]] = {
    "veg": frozenset({"veg"}),
    "jain": frozenset({"veg"}),
    "eggetarian": frozenset({"veg", "egg"}),
    "nonveg": frozenset({"veg", "egg", "nonveg"}),
}

STRICTNESS = {"jain": 3, "veg": 2, "eggetarian": 1, "nonveg": 0}


def normalize_user_diet(value: str | None) -> str | None:
    if value is None:
        return None
    return _DIET_ALIASES.get(value.strip().lower())


def normalize_dish_diet(value: str) -> str:
    out = _DISH_ALIASES.get(value.strip().lower())
    if out is None:
        raise ValueError(f"unknown dish diet {value!r}")
    return out


def stricter(a: str | None, b: str | None) -> str:
    """Combine stored and request diet: a request may tighten but never loosen."""
    cands = [d for d in (a, b) if d]
    if not cands:
        return "nonveg"
    return max(cands, key=lambda d: STRICTNESS[d])


def is_compatible(user_diet: str, dish_diet: str, jain_friendly: bool) -> bool:
    if dish_diet not in MATRIX[user_diet]:
        return False
    if user_diet == "jain" and not jain_friendly:
        return False
    return True


def violation_reason(user_diet: str, dish_diet: str, jain_friendly: bool) -> str | None:
    if is_compatible(user_diet, dish_diet, jain_friendly):
        return None
    if user_diet == "jain" and dish_diet == "veg":
        return "Dish is not marked Jain-friendly"
    return f"{dish_diet} dish is not allowed for a {user_diet} diet"
