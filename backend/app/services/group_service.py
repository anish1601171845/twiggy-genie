"""Group ordering (bonus).

* Host creates a group for one restaurant and gets a secret, expiring invite token (stored hashed).
* Authenticated participants join and set their own items. Each member's items are validated
  against THAT member's diet/allergens; other members never see anyone's allergy data.
* Only the host can check out. Items are added to the host cart through the normal cart service,
  so they are also validated against the host's restrictions and budget (the delivery goes to the
  host), then the normal preview -> explicit approval -> place flow applies.
* No real payment collection; contributions are informational.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import CommerceError
from app.guardrails.policy import assert_dish_allowed
from app.models import Dish, GroupOrder, GroupOrderMember, Restaurant
from app.services import cart_service, catalog_service, confirmation_service, pricing
from app.services.context import UserContext
from app.utils.clock import now_utc
from app.utils.money import paise_to_rupees


def _h(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _aware(dt):  # type: ignore[no-untyped-def]
    return dt if dt.tzinfo else dt.replace(tzinfo=now_utc().tzinfo)


async def create(db: AsyncSession, ctx: UserContext, restaurant_id: str, ttl_minutes: int) -> dict[str, Any]:
    r = await catalog_service.get_restaurant(db, restaurant_id)
    token = secrets.token_urlsafe(24)
    g = GroupOrder(host_user_id=ctx.user_id, restaurant_id=r.id, invite_token_hash=_h(token),
                   expires_at=now_utc() + timedelta(minutes=ttl_minutes))
    db.add(g)
    await db.flush()
    db.add(GroupOrderMember(group_id=g.id, user_id=ctx.user_id, display_name=ctx.user.display_name or "Host"))
    await db.commit()
    return {"group_id": g.id, "invite_token": token, "expires_at": _aware(g.expires_at).isoformat(),
            "restaurant": {"restaurant_id": r.id, "name": r.name}}


async def _member_group(db: AsyncSession, ctx: UserContext, group_id: str, lock: bool = False) -> GroupOrder:
    q = select(GroupOrder).where(GroupOrder.id == group_id)
    if lock:
        q = q.with_for_update()
    g = (await db.execute(q)).scalars().first()
    if g is None:
        raise CommerceError("NOT_FOUND", "Group not found.")
    m = (await db.execute(select(GroupOrderMember).where(GroupOrderMember.group_id == g.id,
                                                         GroupOrderMember.user_id == ctx.user_id))).scalars().first()
    if m is None:
        raise CommerceError("NOT_FOUND", "Group not found.")
    return g


async def join(db: AsyncSession, ctx: UserContext, invite_token: str, name: str) -> dict[str, Any]:
    g = (await db.execute(select(GroupOrder).where(GroupOrder.invite_token_hash == _h(invite_token)))).scalars().first()
    if g is None or g.status != "OPEN" or _aware(g.expires_at) < now_utc():
        raise CommerceError("GROUP_CLOSED", "This invitation is invalid or has expired.")
    exists = (await db.execute(select(GroupOrderMember).where(GroupOrderMember.group_id == g.id,
                                                              GroupOrderMember.user_id == ctx.user_id))).scalars().first()
    if not exists:
        db.add(GroupOrderMember(group_id=g.id, user_id=ctx.user_id, display_name=name[:60] or "Guest"))
        await db.commit()
    return await view(db, ctx, g.id)


async def set_items(db: AsyncSession, ctx: UserContext, group_id: str, items: list[dict]) -> dict[str, Any]:
    g = await _member_group(db, ctx, group_id, lock=True)
    if g.status != "OPEN" or _aware(g.expires_at) < now_utc():
        raise CommerceError("GROUP_CLOSED", "The group order is closed.")
    r = await db.get(Restaurant, g.restaurant_id)
    assert r is not None
    clean = []
    for it in items:
        d = await db.get(Dish, it["dish_id"].upper())
        if d is None or d.restaurant_id != g.restaurant_id:
            raise CommerceError("DISH_NOT_FOUND", "Dish is not on this group's restaurant menu.")
        assert_dish_allowed(d, r, ctx.constraints())  # this member's own restrictions
        clean.append({"dish_id": d.id, "quantity": int(it["quantity"])})
    m = (await db.execute(select(GroupOrderMember).where(GroupOrderMember.group_id == g.id,
                                                         GroupOrderMember.user_id == ctx.user_id))).scalars().one()
    m.items = clean
    g.version += 1
    await db.commit()
    return await view(db, ctx, g.id)


async def view(db: AsyncSession, ctx: UserContext, group_id: str) -> dict[str, Any]:
    g = await _member_group(db, ctx, group_id)
    r = await db.get(Restaurant, g.restaurant_id)
    members = (await db.execute(select(GroupOrderMember).where(GroupOrderMember.group_id == g.id)
                                .order_by(GroupOrderMember.created_at))).scalars().all()
    out: list[dict[str, Any]] = []
    subtotal = 0
    for m in members:
        lines, mt = [], 0
        for it in m.items:
            d = await db.get(Dish, it["dish_id"])
            if d:
                lt = d.price_paise * it["quantity"]
                mt += lt
                lines.append({"dish_id": d.id, "name": d.name, "quantity": it["quantity"], "line_total": paise_to_rupees(lt)})
        subtotal += mt
        out.append({"name": m.display_name, "is_host": m.user_id == g.host_user_id, "is_you": m.user_id == ctx.user_id,
                    "items": lines, "food_subtotal": paise_to_rupees(mt)})
    bill = pricing.compute(subtotal, r.delivery_fee_paise if r else 0)
    n = max(1, len(members))
    shared = (bill.total_paise - subtotal) / n
    for entry in out:  # contribution: own food + equal share of fees and tax
        entry["suggested_contribution"] = round(float(entry["food_subtotal"]) + shared / 100, 2)  # type: ignore[arg-type]
    return {"group_id": g.id, "status": g.status, "version": g.version, "expires_at": _aware(g.expires_at).isoformat(),
            "restaurant": {"restaurant_id": g.restaurant_id, "name": r.name if r else ""},
            "members": out, "bill": bill.as_dict(), "you_are_host": g.host_user_id == ctx.user_id,
            "note": "No payment is collected; contributions are informational."}


async def checkout(db: AsyncSession, ctx: UserContext, group_id: str) -> dict[str, Any]:
    g = await _member_group(db, ctx, group_id, lock=True)
    if g.host_user_id != ctx.user_id:
        raise CommerceError("FORBIDDEN", "Only the host can check out the group order.")
    if g.status != "OPEN":
        raise CommerceError("GROUP_CLOSED", "The group order is closed.")
    members = (await db.execute(select(GroupOrderMember).where(GroupOrderMember.group_id == g.id))).scalars().all()
    totals: dict[str, int] = {}
    for m in members:
        for it in m.items:
            totals[it["dish_id"]] = totals.get(it["dish_id"], 0) + it["quantity"]
    if not totals:
        raise CommerceError("CART_EMPTY", "Nobody has added items yet.")
    g.status = "LOCKED"
    await db.commit()
    await cart_service.clear(db, ctx)
    for did, q in totals.items():
        await cart_service.add_item(db, ctx, did, min(q, cart_service.MAX_QTY))
    preview = await confirmation_service.preview(db, ctx)
    return {"group": await view(db, ctx, g.id), "preview": preview}
