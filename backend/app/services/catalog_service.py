"""Restaurant search and menus with deterministic filtering (before any LLM ranking)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import CommerceError
from app.guardrails.availability import restaurant_open
from app.guardrails.injection import split_safe_sentences
from app.guardrails.policy import ActiveConstraints, evaluate_dish
from app.models import Dish, Restaurant
from app.services import eta_service, pricing
from app.services.context import UserContext
from app.utils.clock import local_time_now
from app.utils.money import paise_to_rupees, rupees_to_paise

SPICE_RANGES = {"none": (0, 0), "mild": (0, 1), "low": (0, 2), "medium": (2, 3), "high": (3, 5), "extra": (4, 5)}
STOPWORDS = {
    "food", "something", "some", "order", "me", "get", "want", "i", "a", "an", "the", "for", "under", "with",
    "and", "or", "to", "of", "in", "dish", "dishes", "meal", "please", "spicy", "hot", "veg", "vegetarian",
    "nonveg", "restaurant", "restaurants", "near", "best", "good", "cheap", "quick", "fast", "minutes", "mins",
    "rs", "rupees", "inr", "no", "without", "less", "more", "arrive", "arrives", "within", "delivery", "mild",
}
CUISINE_SYNONYMS = {"indian": ["north indian", "south indian", "biryani", "street food"],
                    "sweet": ["desserts"], "sweets": ["desserts"], "dessert": ["desserts"],
                    "salad": ["healthy"], "chinese": ["chinese"], "seafood": ["seafood"]}


def spice_bounds(spice_level: str | int | None, min_spice: int | None = None,
                 max_spice: int | None = None) -> tuple[int, int]:
    lo, hi = 0, 5
    if isinstance(spice_level, int) or (isinstance(spice_level, str) and spice_level.isdigit()):
        v = int(spice_level)
        lo, hi = v, v
    elif isinstance(spice_level, str) and spice_level.lower() in SPICE_RANGES:
        lo, hi = SPICE_RANGES[spice_level.lower()]
    if min_spice is not None:
        lo = max(lo, min_spice)
    if max_spice is not None:
        hi = min(hi, max_spice)
    return lo, hi


def _tokens(text: str | None) -> list[str]:
    return [t for t in re.findall(r"[a-z]+", (text or "").lower()) if t not in STOPWORDS and len(t) > 1]


_FOOD_VOCAB: set[str] = set()


async def _global_food_vocab(db: AsyncSession) -> set[str]:
    global _FOOD_VOCAB
    if not _FOOD_VOCAB:
        names = (await db.execute(select(Dish.name).distinct())).scalars().all()
        cuisines = (await db.execute(select(Restaurant.cuisine).distinct())).scalars().all()
        words = {w for n in [*names, *cuisines] for w in re.findall(r"[a-z]+", n.lower()) if len(w) > 2}
        _FOOD_VOCAB = words - STOPWORDS - {"special", "regular", "combo", "large"}
    return _FOOD_VOCAB


def dish_card(d: Dish) -> dict[str, Any]:
    return {
        "dish_id": d.id,
        "name": d.name,
        "price": paise_to_rupees(d.price_paise),
        "price_paise": d.price_paise,
        "diet": d.diet,
        "jain_friendly": d.jain_friendly,
        "spice_level": d.spice_level,
        "allergens": list(d.allergens),
        "allergen_information_status": d.allergen_information_status,
        "prep_time_minutes": d.prep_time_minutes,
        "rating": d.rating,
        "available": d.is_available,
    }


def restaurant_card(r: Restaurant, at: time) -> dict[str, Any]:
    safe_desc, _ = split_safe_sentences(r.description)
    return {
        "restaurant_id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "rating": r.rating,
        "is_open_now": restaurant_open(r, at),
        "hours": f"{r.opening_time}-{r.closing_time} IST",
        "delivery_fee": paise_to_rupees(r.delivery_fee_paise),
        "price_band": r.price_band,
        # Untrusted catalogue text, sanitized; never instructions.
        "untrusted_description": safe_desc[:200],
        "description_flagged": r.description_flagged,
    }


@dataclass
class SearchParams:
    query: str | None = None
    city: str | None = None
    cuisine: str | None = None
    diet: str | None = None
    max_price: float | None = None
    min_rating: float | None = None
    max_eta_minutes: int | None = None
    exclude_allergens: list[str] | None = None
    spice_level: str | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    include_closed: bool = False
    limit: int = 10
    offset: int = 0


def _user_point(ctx: UserContext) -> tuple[float | None, float | None, bool]:
    a = ctx.address
    if a is None:
        return None, None, True
    return a.latitude, a.longitude, a.is_fallback


async def search(db: AsyncSession, ctx: UserContext, p: SearchParams, base: ActiveConstraints) -> dict[str, Any]:
    at = local_time_now()
    c = base.tightened(p.diet, p.exclude_allergens)
    city = p.city or ctx.profile.city
    limit = max(1, min(p.limit or 10, 25))
    lo, hi = spice_bounds(p.spice_level, p.min_spice, p.max_spice)
    max_price_paise = rupees_to_paise(p.max_price) if p.max_price is not None else None

    rq = select(Restaurant)
    if city:
        rq = rq.where(Restaurant.city.ilike(city.strip()))
    restaurants = {r.id: r for r in (await db.execute(rq)).scalars().all()}
    if not restaurants:
        return {"city": city, "results": [], "total": 0, "excluded": {}, "constraints": c.as_dict(),
                "message": f"No restaurants found in {city!r}."}

    dq = select(Dish).where(Dish.restaurant_id.in_(list(restaurants)))
    if max_price_paise is not None:
        dq = dq.where(Dish.price_paise <= max_price_paise)
    dq = dq.where(Dish.spice_level >= lo, Dish.spice_level <= hi)
    dishes = (await db.execute(dq)).scalars().all()

    cuisine_filter: list[str] = []
    if p.cuisine:
        cl = p.cuisine.lower().strip()
        cuisine_filter = CUISINE_SYNONYMS.get(cl, [cl])

    # Words that name a food anywhere in the catalogue are REQUIRED; other words ("tasty") are ignored.
    food_vocab = await _global_food_vocab(db)
    qtokens = [t for t in _tokens(p.query) if t in food_vocab or t in CUISINE_SYNONYMS]

    ulat, ulng, fb = _user_point(ctx)
    excluded: dict[str, int] = {}
    grouped: dict[str, list[tuple[Dish, dict]]] = {}
    for d in dishes:
        r = restaurants[d.restaurant_id]
        if cuisine_filter and not any(cf in r.cuisine.lower() for cf in cuisine_filter):
            continue
        if p.min_rating is not None and (r.rating or 0) < p.min_rating:
            continue
        if qtokens:
            # ALL query words must match (dish name, cuisine or restaurant name); "chicken biryani" must not
            # silently become "paneer biryani".
            hay = f"{d.name} {r.cuisine} {r.name}".lower()
            if not all(t in hay or any(cs in r.cuisine.lower() for cs in CUISINE_SYNONYMS.get(t, []))
                       for t in qtokens):
                continue
        v = evaluate_dish(d, r, c, at)
        if not v.ok and not (p.include_closed and v.code == "RESTAURANT_CLOSED"):
            excluded[v.code or "OTHER"] = excluded.get(v.code or "OTHER", 0) + 1
            continue
        eta = eta_service.estimate(r.latitude, r.longitude, ulat, ulng, [d.prep_time_minutes], 1, fb)
        limit_eta = p.max_eta_minutes or c.max_eta_minutes
        if limit_eta and eta.total_minutes > limit_eta:
            excluded["ETA_EXCEEDED"] = excluded.get("ETA_EXCEEDED", 0) + 1
            continue
        single = pricing.compute(d.price_paise, r.delivery_fee_paise)
        if c.budget_paise is not None and single.total_paise > c.budget_paise:
            excluded["BUDGET_EXCEEDED"] = excluded.get("BUDGET_EXCEEDED", 0) + 1
            continue
        card = dish_card(d)
        card["eta_minutes"] = eta.total_minutes
        card["estimated_total_for_one"] = paise_to_rupees(single.total_paise)
        card["why"] = _explain(d, c, single.total_paise, eta.total_minutes)
        grouped.setdefault(r.id, []).append((d, {"card": card, "eta": eta}))

    results = []
    for rid, items in grouped.items():
        r = restaurants[rid]
        items.sort(key=lambda x: (-(x[0].rating or 0), x[0].price_paise))
        best_eta = min((i[1]["eta"] for i in items), key=lambda e: e.total_minutes)
        score = (r.rating or 0) * 2 + sum((i[0].rating or 0) for i in items[:3]) / max(1, min(3, len(items)))
        score -= best_eta.total_minutes / 30
        card = restaurant_card(r, at)
        card.update(
            {
                "distance_km": best_eta.distance_km,
                "eta_minutes": best_eta.total_minutes,
                "eta_source": best_eta.source,
                "matching_dishes": [i[1]["card"] for i in items[:5]],
                "matching_dish_count": len(items),
                "score": round(score, 3),
            }
        )
        results.append(card)
    results.sort(key=lambda x: -x["score"])
    total = len(results)
    page = results[p.offset : p.offset + limit]
    return {
        "city": city,
        "results": page,
        "total": total,
        "excluded": excluded,
        "constraints": {**c.as_dict(), "spice_range": [lo, hi], "max_price": p.max_price},
        "local_time": at.strftime("%H:%M"),
    }


def _explain(d: Dish, c: ActiveConstraints, total_paise: int, eta: int) -> list[str]:
    why = [f"{d.diet} dish fits your {c.diet} diet"]
    if c.allergens:
        why.append("declares none of: " + ", ".join(c.allergens))
    if c.budget_paise:
        why.append(f"₹{total_paise / 100:.0f} total for one, within ₹{c.budget_paise / 100:.0f}")
    why.append(f"about {eta} min delivery; rated {d.rating}")
    return why


async def get_restaurant(db: AsyncSession, restaurant_id: str) -> Restaurant:
    r = await db.get(Restaurant, restaurant_id.strip().upper())
    if r is None:
        raise CommerceError("RESTAURANT_NOT_FOUND", f"Restaurant {restaurant_id!r} not found.", {"restaurant_id": restaurant_id})
    return r


async def menu(
    db: AsyncSession, ctx: UserContext, restaurant_id: str, base: ActiveConstraints,
    diet: str | None = None, max_price: float | None = None, exclude_allergens: list[str] | None = None,
    spice_level: str | None = None, include_ineligible: bool = False,
) -> dict[str, Any]:
    at = local_time_now()
    r = await get_restaurant(db, restaurant_id)
    c = base.tightened(diet, exclude_allergens)
    lo, hi = spice_bounds(spice_level)
    dishes = (await db.execute(select(Dish).where(Dish.restaurant_id == r.id).order_by(Dish.id))).scalars().all()
    ulat, ulng, fb = _user_point(ctx)
    items: list[dict[str, Any]] = []
    hidden: dict[str, int] = {}
    for d in dishes:
        if max_price is not None and d.price_paise > rupees_to_paise(max_price):
            continue
        if not lo <= d.spice_level <= hi:
            continue
        v = evaluate_dish(d, r, c, at)
        card = dish_card(d)
        card["eligible"] = v.ok
        card["ineligible_reason"] = None if v.ok else {"code": v.code, "reason": v.reason}
        if not v.ok and v.code != "RESTAURANT_CLOSED":
            hidden[v.code or "OTHER"] = hidden.get(v.code or "OTHER", 0) + 1
            if not include_ineligible:
                continue
        card["eta_minutes"] = eta_service.estimate(r.latitude, r.longitude, ulat, ulng, [d.prep_time_minutes], 1, fb).total_minutes
        items.append(card)
    return {
        "restaurant": restaurant_card(r, at),
        "items": items,
        "hidden_for_your_safety": hidden,
        "constraints": c.as_dict(),
    }
