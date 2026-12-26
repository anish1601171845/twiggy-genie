"""Explainable recommendations: time of day + preference memory + all safety constraints.

Deterministic scoring; recommendations never add to cart or order by themselves.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.guardrails.policy import ActiveConstraints
from app.services import catalog_service, preference_service, weather_service
from app.services.context import UserContext
from app.utils.clock import local_time_now, meal_slot

SLOT_KEYWORDS = {
    "breakfast": ["idli", "dosa", "upma", "vada", "paratha", "poha", "khichdi"],
    "lunch": ["thali", "biryani", "rice", "dal", "paneer", "curry", "bowl"],
    "snacks": ["pav", "puri", "chaat", "dabeli", "roll", "chikki", "vada"],
    "dinner": ["biryani", "paneer", "chicken", "noodles", "rice", "masala", "josh"],
    "late_night": ["biryani", "roll", "noodles", "rice", "brownie", "jamun"],
}
WEATHER_HINTS = {
    "rain": ["pakora", "vada", "pav", "chai", "bhaji", "dosa", "soup", "maggi"],
    "hot": ["salad", "custard", "chaat", "lassi", "kulfi", "juice", "curd"],
    "cold": ["soup", "biryani", "masala", "chai", "halwa", "paratha"],
    "pleasant": [],
}
WEATHER_REASON = {"rain": "great on a rainy day", "hot": "light for hot weather", "cold": "warming for a cool day"}


async def recommend(db: AsyncSession, ctx: UserContext, base: ActiveConstraints, city: str | None = None,
                    limit: int = 5, weather: str | None = None) -> dict[str, Any]:
    at = local_time_now()
    slot = meal_slot(at)
    prefs = await preference_service.get(db, ctx.user_id)
    fav_ids = {p["key"] for p in prefs["favorites"] + prefs["frequent_dishes"]}
    fav_cuisines = {p["key"].lower() for p in prefs["cuisines"]}
    res = await catalog_service.search(db, ctx, catalog_service.SearchParams(city=city, limit=25), base)
    live = None
    if weather and weather.lower() in weather_service.VALID:
        weather = weather.lower()
    else:
        live = await weather_service.current(city or ctx.profile.city)
        weather = live["condition"] if live else None
    kws = SLOT_KEYWORDS[slot]
    wkws = WEATHER_HINTS.get(weather or "", [])
    scored = []
    for r in res["results"]:
        for d in r["matching_dishes"]:
            name = d["name"].lower()
            s = (d.get("rating") or 0) + (r.get("rating") or 0) / 2
            reasons = list(d.get("why", []))
            if any(k in name for k in kws):
                s += 1.5
                reasons.append(f"popular for {slot.replace('_', ' ')}")
            if wkws and any(k in name for k in wkws):
                s += 1.0
                reasons.append(WEATHER_REASON[weather])  # type: ignore[index]
            if d["dish_id"] in fav_ids:
                s += 2
                reasons.append("you've ordered this before")
            if r["cuisine"].lower() in fav_cuisines:
                s += 0.5
                reasons.append(f"you often pick {r['cuisine']}")
            s -= d.get("eta_minutes", 30) / 40
            scored.append({"restaurant_id": r["restaurant_id"], "restaurant": r["name"], **d,
                           "score": round(s, 2), "reasons": reasons})
    scored.sort(key=lambda x: -x["score"])
    seen, out = set(), []
    for x in scored:
        base_name = x["name"].split(" (")[0]
        if base_name in seen:
            continue
        seen.add(base_name)
        out.append(x)
        if len(out) >= limit:
            break
    return {"meal_slot": slot, "local_time": at.strftime("%H:%M"), "weather": weather or "unavailable",
            "weather_detail": live or ({"condition": weather, "source": "request"} if weather else None),
            "recommendations": out, "constraints": res["constraints"],
            "note": "Suggestions only. Nothing is added to your cart until you ask."}
