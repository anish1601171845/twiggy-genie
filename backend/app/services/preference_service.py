"""Preference memory (G2): deterministic scoring from past orders and explicit favourites.

Preferences only rank suggestions; they never override current instructions or safety rules,
and never trigger automatic reordering.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Restaurant, UserPreference
from app.utils.clock import local_time_now, meal_slot


async def _bump(db: AsyncSession, user_id: str, kind: str, key: str, value: dict, by: int = 1,
                source: str = "orders") -> None:
    row = (await db.execute(select(UserPreference).where(
        UserPreference.user_id == user_id, UserPreference.kind == kind, UserPreference.key == key))).scalars().first()
    if row is None:
        db.add(UserPreference(user_id=user_id, kind=kind, key=key, value=value, score=by, source=source))
    else:
        row.score += by
        row.value = value


async def record_order(db: AsyncSession, user_id: str, r: Restaurant, items: list[dict]) -> None:
    for it in items:
        await _bump(db, user_id, "dish", it["dish_id"],
                    {"name": it["name"], "restaurant_id": r.id, "restaurant": r.name}, it["quantity"])
    await _bump(db, user_id, "cuisine", r.cuisine, {"cuisine": r.cuisine})
    await _bump(db, user_id, "time_slot", meal_slot(local_time_now()), {})


async def add_favorite(db: AsyncSession, user_id: str, dish_id: str, name: str) -> None:
    await _bump(db, user_id, "favorite", dish_id, {"name": name}, 5, source="explicit")
    await db.commit()


async def get(db: AsyncSession, user_id: str) -> dict[str, Any]:
    rows = (await db.execute(select(UserPreference).where(UserPreference.user_id == user_id)
                             .order_by(UserPreference.score.desc()))).scalars().all()
    out: dict[str, list] = {"favorites": [], "frequent_dishes": [], "cuisines": [], "time_slots": []}
    for r in rows:
        entry = {"key": r.key, "score": r.score, **r.value}
        {"favorite": out["favorites"], "dish": out["frequent_dishes"], "cuisine": out["cuisines"],
         "time_slot": out["time_slots"]}.get(r.kind, []).append(entry)
    for k in out:
        out[k] = out[k][:5]
    return out


async def clear(db: AsyncSession, user_id: str) -> None:
    await db.execute(delete(UserPreference).where(UserPreference.user_id == user_id))
    await db.commit()
