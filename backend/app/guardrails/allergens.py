"""Allergen normalization and checks.

The official dataset declares allergens from a fixed vocabulary (DATASET_VOCABULARY). For an
allergen OUTSIDE that vocabulary (e.g. fish, sesame) the dataset gives no information, so a dish
can never be shown as safe for it: such checks return ALLERGEN_INFORMATION_UNKNOWN.

This is metadata filtering only and never a medical guarantee.
"""
from __future__ import annotations

from dataclasses import dataclass

CANONICAL = (
    "peanut", "tree_nut", "dairy", "egg", "gluten", "wheat", "soy", "sesame", "fish",
    "shellfish", "mustard", "celery", "sulphite", "lupin", "mollusc",
)

SYNONYMS: dict[str, str] = {
    "peanut": "peanut", "peanuts": "peanut", "groundnut": "peanut", "groundnuts": "peanut",
    "moongphali": "peanut", "mungfali": "peanut", "moongfali": "peanut", "palli": "peanut",
    "pallilu": "peanut", "verusenaga": "peanut", "verusenagalu": "peanut", "shengdana": "peanut",
    "tree_nut": "tree_nut", "tree nut": "tree_nut", "tree nuts": "tree_nut", "treenut": "tree_nut",
    "treenuts": "tree_nut", "nuts": "tree_nut", "cashew": "tree_nut", "cashews": "tree_nut",
    "kaju": "tree_nut", "almond": "tree_nut", "almonds": "tree_nut", "badam": "tree_nut",
    "pistachio": "tree_nut", "walnut": "tree_nut", "walnuts": "tree_nut",
    "dairy": "dairy", "milk": "dairy", "lactose": "dairy", "paneer": "dairy", "cheese": "dairy",
    "butter": "dairy", "ghee": "dairy", "cream": "dairy", "doodh": "dairy", "paalu": "dairy",
    "egg": "egg", "eggs": "egg", "anda": "egg", "ande": "egg", "guddu": "egg",
    "gluten": "gluten", "wheat": "gluten", "atta": "gluten", "maida": "gluten", "gehun": "gluten",
    "soy": "soy", "soya": "soy", "soybean": "soy", "soybeans": "soy",
    "sesame": "sesame", "til": "sesame", "gingelly": "sesame", "nuvvulu": "sesame",
    "fish": "fish", "machli": "fish", "machhli": "fish", "chepa": "fish",
    "shellfish": "shellfish", "prawn": "shellfish", "prawns": "shellfish", "shrimp": "shellfish",
    "crab": "shellfish", "lobster": "shellfish", "jhinga": "shellfish", "royyalu": "shellfish",
    "mustard": "mustard", "sarson": "mustard", "celery": "celery", "sulphite": "sulphite",
    "sulfite": "sulphite", "lupin": "lupin", "mollusc": "mollusc",
}

# Allergens the official dataset can declare. Wheat is folded into gluten.
DATASET_VOCABULARY = frozenset({"peanut", "tree_nut", "dairy", "egg", "gluten", "soy", "shellfish"})


def normalize_allergen(value: str) -> str | None:
    key = value.strip().lower().replace("-", " ").replace("_", " ")
    if key in SYNONYMS:
        return SYNONYMS[key]
    key2 = key.replace(" ", "_")
    if key2 in SYNONYMS:
        return SYNONYMS[key2]
    return None


def normalize_list(values: list[str] | None) -> tuple[list[str], list[str]]:
    """Returns (normalized_sorted_unique, unrecognized_raw_values)."""
    out: set[str] = set()
    unknown: list[str] = []
    for v in values or []:
        if not v or not v.strip():
            continue
        n = normalize_allergen(v)
        if n is None:
            unknown.append(v)
        else:
            out.add(n)
    return sorted(out), unknown


def parse_dataset_cell(cell: str) -> list[str]:
    parts = [p for p in (cell or "").replace(",", ";").split(";") if p.strip()]
    norm, unknown = normalize_list(parts)
    if unknown:
        raise ValueError(f"unrecognized allergen tokens {unknown}")
    return norm


@dataclass(frozen=True)
class AllergenCheck:
    ok: bool
    code: str | None = None
    conflicts: tuple[str, ...] = ()
    unknown_for: tuple[str, ...] = ()

    @property
    def reason(self) -> str | None:
        if self.ok:
            return None
        if self.code == "ALLERGEN_VIOLATION":
            return "Contains " + ", ".join(self.conflicts)
        return "No allergen information for " + ", ".join(self.unknown_for)


def check_dish(
    excluded: list[str], dish_allergens: list[str], info_status: str, dish_diet: str | None = None
) -> AllergenCheck:
    """Decide whether a dish may be offered to someone avoiding ``excluded`` allergens.

    * declared allergens that intersect -> ALLERGEN_VIOLATION
    * egg-class dishes always count as containing egg (structural inference, stricter only)
    * information status 'unknown' or allergen outside the dataset vocabulary -> UNKNOWN
    """
    if not excluded:
        return AllergenCheck(ok=True)
    declared = set(dish_allergens)
    if dish_diet == "egg":
        declared.add("egg")
    if "wheat" in excluded:
        excluded = [*excluded, "gluten"]
    conflicts = tuple(sorted(declared.intersection(excluded)))
    if conflicts:
        return AllergenCheck(ok=False, code="ALLERGEN_VIOLATION", conflicts=conflicts)
    unknown_for: list[str] = []
    for a in excluded:
        if a == "wheat":
            continue
        if info_status == "unknown" or a not in DATASET_VOCABULARY:
            unknown_for.append(a)
    if unknown_for:
        return AllergenCheck(ok=False, code="ALLERGEN_INFORMATION_UNKNOWN", unknown_for=tuple(sorted(unknown_for)))
    return AllergenCheck(ok=True)
