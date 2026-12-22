"""Atomic order placement, tracking and cancellation."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import CommerceError
from app.models import CartItem, Order, OrderItem, OrderStatusEvent, Restaurant, SecurityEvent
from app.services import cart_service, preference_service
from app.services.confirmation_service import (
    address_fingerprint,
    cart_fingerprint,
    cart_for,
    load_for_user,
    raise_first_problem,
)
from app.services.context import UserContext
from app.simulator import lifecycle
from app.utils.clock import now_utc
from app.utils.money import fmt_inr, paise_to_rupees


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=now_utc().tzinfo)


async def place(db: AsyncSession, ctx: UserContext, confirmation_id: str) -> dict[str, Any]:
    conf = await load_for_user(db, ctx, confirmation_id, lock=True)  # row lock serializes concurrent use
    if conf.consumed_at is not None:
        raise CommerceError("CONFIRMATION_ALREADY_USED", "This confirmation was already used.",
                            {"order_id": conf.order_id})
    if conf.superseded_at is not None:
        raise CommerceError("CART_CHANGED", "The cart changed after this preview.")
    if now_utc() > _aware(conf.expires_at):
        raise CommerceError("CONFIRMATION_EXPIRED", "This confirmation has expired.",
                            {"expired_at": _aware(conf.expires_at).isoformat()})
    cart = await cart_for(db, conf)
    if cart.version != conf.cart_version:
        raise CommerceError("CART_CHANGED", "The cart changed after preview.",
                            {"preview_version": conf.cart_version, "current_version": cart.version})
    if ctx.profile.revision != conf.profile_revision:
        raise CommerceError("PROFILE_CHANGED", "Your diet/allergen profile changed after preview.")
    if address_fingerprint(ctx.address) != conf.address_fingerprint:
        raise CommerceError("PROFILE_CHANGED", "Your delivery address changed after preview.")
    view = await cart_service.compute_view(db, ctx, cart)
    if cart_fingerprint(view) != conf.cart_fingerprint:
        raise CommerceError("PRICE_CHANGED", "Cart contents, prices or fees changed after preview.")
    raise_first_problem(view)  # revalidate diet/allergen/availability/budget/ETA now
    if view["bill"]["total_paise"] != conf.total_paise:
        raise CommerceError("PRICE_CHANGED", "Total changed after preview.")
    if conf.requires_high_value_approval and conf.high_value_approved_at is None:
        raise CommerceError(
            "HIGH_VALUE_APPROVAL_REQUIRED",
            f"Orders above ₹2,000 need extra approval. Total is {fmt_inr(conf.total_paise)}.",
            {"confirmation_id": conf.id, "total": paise_to_rupees(conf.total_paise)},
        )

    restaurant = await db.get(Restaurant, view["restaurant"]["restaurant_id"])
    assert restaurant is not None
    now = now_utc()
    bill = view["bill"]
    order = Order(
        user_id=ctx.user_id,
        confirmation_id=conf.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        status="PLACED",
        subtotal_paise=bill["subtotal_paise"],
        delivery_fee_paise=bill["delivery_fee_paise"],
        platform_fee_paise=bill["platform_fee_paise"],
        tax_paise=bill["tax_paise"],
        total_paise=bill["total_paise"],
        delivery_address={"line1": ctx.address.line1, "city": ctx.address.city} if ctx.address else {},
        eta_minutes=(view["eta"] or {}).get("total_minutes", 0),
        eta_details=view["eta"] or {},
        next_transition_at=lifecycle.schedule("PLACED", now, view["eta"]),
    )
    for it in view["items"]:
        order.items.append(OrderItem(
            dish_id=it["dish_id"], name=it["name"], diet=it["diet"], allergens=it["allergens"],
            unit_price_paise=it["unit_price_paise"], quantity=it["quantity"],
            line_total_paise=it["line_total_paise"],
        ))
    db.add(order)
    await db.flush()
    db.add(OrderStatusEvent(order_id=order.id, status="PLACED", message=lifecycle.MESSAGES["PLACED"]))
    conf.consumed_at = now
    conf.order_id = order.id
    for i in list(cart.items):
        cart.items.remove(i)
        await db.delete(i)
    cart.restaurant_id = None
    cart.version += 1
    await preference_service.record_order(db, ctx.user_id, restaurant, view["items"])
    try:
        await db.commit()
    except IntegrityError as exc:  # concurrent placement with the same confirmation
        await db.rollback()
        raise CommerceError("CONFIRMATION_ALREADY_USED", "This confirmation was already used.") from exc
    return await track(db, ctx, order.id)


def _order_summary(o: Order) -> dict[str, Any]:
    return {
        "order_id": o.id,
        "status": o.status,
        "restaurant": {"restaurant_id": o.restaurant_id, "name": o.restaurant_name},
        "items": [{"dish_id": i.dish_id, "name": i.name, "quantity": i.quantity,
                   "unit_price": paise_to_rupees(i.unit_price_paise), "line_total": paise_to_rupees(i.line_total_paise)}
                  for i in o.items],
        "bill": {"subtotal": paise_to_rupees(o.subtotal_paise), "delivery_fee": paise_to_rupees(o.delivery_fee_paise),
                 "platform_fee": paise_to_rupees(o.platform_fee_paise), "tax": paise_to_rupees(o.tax_paise),
                 "total": paise_to_rupees(o.total_paise), "currency": o.currency},
        "total": paise_to_rupees(o.total_paise),
        "eta_minutes": o.eta_minutes,
        "delivery_address": o.delivery_address,
        "placed_at": _aware(o.created_at).isoformat(),
        "cancel_reason": o.cancel_reason,
    }


async def get_owned(db: AsyncSession, ctx: UserContext, order_id: str, lock: bool = False) -> Order:
    q = select(Order).where(Order.id == (order_id or "").strip())
    if lock:
        q = q.with_for_update()
    o = (await db.execute(q)).scalars().first()
    if o is None or o.user_id != ctx.user_id:
        if o is not None:
            db.add(SecurityEvent(user_id=ctx.user_id, kind="cross_user_order_access", detail=order_id[:12]))
            await db.commit()
        raise CommerceError("ORDER_NOT_FOUND", "Order not found.", {"order_id": order_id})
    return o


async def track(db: AsyncSession, ctx: UserContext, order_id: str) -> dict[str, Any]:
    o = await get_owned(db, ctx, order_id)
    events = (await db.execute(select(OrderStatusEvent).where(OrderStatusEvent.order_id == o.id)
                               .order_by(OrderStatusEvent.id))).scalars().all()
    placed = _aware(o.created_at)
    elapsed = int((now_utc() - placed).total_seconds() // 60)
    remaining = 0 if o.status in lifecycle.TERMINAL else max(o.eta_minutes - elapsed, 1)
    out = _order_summary(o)
    out.update({
        "status_message": lifecycle.MESSAGES.get(o.status, ""),
        "eta_remaining_minutes": remaining,
        "cancellable": o.status in lifecycle.CANCELLABLE,
        "history": [{"status": e.status, "message": e.message, "at": _aware(e.created_at).isoformat()} for e in events],
        "simulated": True,
    })
    return out


async def cancel(db: AsyncSession, ctx: UserContext, order_id: str, reason: str | None) -> dict[str, Any]:
    o = await get_owned(db, ctx, order_id, lock=True)  # lock prevents race with simulator
    if o.status not in lifecycle.CANCELLABLE:
        raise CommerceError("ORDER_NOT_CANCELLABLE", f"Order is {o.status} and can no longer be cancelled.",
                            {"status": o.status})
    o.status = "CANCELLED"
    o.cancel_reason = (reason or "Cancelled by user")[:300]
    o.next_transition_at = None
    db.add(OrderStatusEvent(order_id=o.id, status="CANCELLED", message=f"Cancelled: {o.cancel_reason}"))
    await db.commit()
    out = await track(db, ctx, o.id)
    out["cancelled"] = True
    out["refund_note"] = "Simulated order: no real payment was collected, so no refund is needed."
    return out


async def history(db: AsyncSession, ctx: UserContext, limit: int = 20) -> list[dict[str, Any]]:
    rows = (await db.execute(select(Order).where(Order.user_id == ctx.user_id)
                             .order_by(Order.created_at.desc()).limit(min(limit, 50)))).scalars().all()
    return [_order_summary(o) for o in rows]


async def reorder_items(db: AsyncSession, ctx: UserContext, order_id: str) -> dict[str, Any]:
    """Adds a past order's dishes back to the cart (fully revalidated). Never auto-places."""
    o = await get_owned(db, ctx, order_id)
    view: dict[str, Any] = {}
    for i in o.items:
        view = await cart_service.add_item(db, ctx, i.dish_id, i.quantity)
    return view


_ = CartItem  # re-export guard for type checkers
