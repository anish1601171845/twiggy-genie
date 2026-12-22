"""Cart operations. Each mutation: lock cart row -> validate -> mutate -> bump version -> supersede previews."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import CommerceError
from app.guardrails.budget import check_total
from app.guardrails.policy import assert_dish_allowed, evaluate_dish
from app.models import Cart, CartItem, Dish, OrderConfirmation, Restaurant
from app.services import eta_service, pricing
from app.services.context import UserContext
from app.utils.clock import local_time_now, now_utc
from app.utils.money import fmt_inr, paise_to_rupees, rupees_to_paise

MAX_QTY = 20


async def get_cart(db: AsyncSession, user_id: str, lock: bool = False) -> Cart:
    q = select(Cart).where(Cart.user_id == user_id)
    if lock:
        q = q.with_for_update()
    cart = (await db.execute(q)).scalars().first()
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            cart = (await db.execute(q)).scalars().one()
    return cart


async def _bump(db: AsyncSession, cart: Cart, reason: str) -> None:
    cart.version += 1
    cart.updated_at = now_utc()
    await db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.cart_id == cart.id,
            OrderConfirmation.consumed_at.is_(None),
            OrderConfirmation.superseded_at.is_(None),
        )
        .values(superseded_at=now_utc())
    )


async def _lines(db: AsyncSession, cart: Cart) -> list[tuple[CartItem, Dish]]:
    if not cart.items:
        return []
    ids = [i.dish_id for i in cart.items]
    dishes = {d.id: d for d in (await db.execute(select(Dish).where(Dish.id.in_(ids)))).scalars().all()}
    return [(i, dishes[i.dish_id]) for i in cart.items]


async def compute_view(db: AsyncSession, ctx: UserContext, cart: Cart) -> dict[str, Any]:
    """Full cart state with bill, ETA and a fresh constraint validation."""
    await db.refresh(cart, attribute_names=["items"])
    c = ctx.constraints(cart)
    lines = await _lines(db, cart)
    restaurant = await db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None
    at = local_time_now()
    items, problems = [], []
    subtotal = 0
    units = 0
    for item, dish in lines:
        line_total = dish.price_paise * item.quantity
        subtotal += line_total
        units += item.quantity
        v = evaluate_dish(dish, restaurant, c, at) if restaurant else None
        if v is not None and not v.ok:
            problems.append({"code": v.code, "dish_id": dish.id, "reason": v.reason})
        items.append(
            {
                "item_id": item.id,
                "dish_id": dish.id,
                "name": dish.name,
                "quantity": item.quantity,
                "unit_price": paise_to_rupees(dish.price_paise),
                "unit_price_paise": dish.price_paise,
                "line_total": paise_to_rupees(line_total),
                "line_total_paise": line_total,
                "diet": dish.diet,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": list(dish.allergens),
                "allergen_information_status": dish.allergen_information_status,
            }
        )
    bill = pricing.compute(subtotal, restaurant.delivery_fee_paise if restaurant else 0)
    eta = None
    if restaurant and lines:
        a = ctx.address
        eta = eta_service.estimate(
            restaurant.latitude, restaurant.longitude, a.latitude if a else None, a.longitude if a else None,
            [d.prep_time_minutes for _, d in lines], units, bool(a and a.is_fallback),
        )
    if c.budget_paise is not None and bill.total_paise > c.budget_paise:
        problems.append({"code": "BUDGET_EXCEEDED", "reason": f"{fmt_inr(bill.total_paise)} > {fmt_inr(c.budget_paise)}"})
    if eta and c.max_eta_minutes and eta.total_minutes > c.max_eta_minutes:
        problems.append({"code": "ETA_EXCEEDED", "reason": f"{eta.total_minutes} min > {c.max_eta_minutes} min"})
    return {
        "cart_id": cart.id,
        "cart_version": cart.version,
        "restaurant": {"restaurant_id": restaurant.id, "name": restaurant.name, "city": restaurant.city} if restaurant else None,
        "items": items,
        "item_count": units,
        "bill": bill.as_dict(),
        "total": paise_to_rupees(bill.total_paise),
        "currency": "INR",
        "eta": eta.as_dict() if eta else None,
        "constraints": c.as_dict(),
        "budget_remaining": paise_to_rupees(c.budget_paise - bill.total_paise) if c.budget_paise is not None else None,
        "validation": {"ok": not problems and bool(items), "problems": problems},
    }


async def _bill_after(db: AsyncSession, cart: Cart, restaurant: Restaurant, dish_qty: dict[str, int]) -> int:
    lines = await _lines(db, cart)
    qty = {d.id: i.quantity for i, d in lines}
    prices = {d.id: d.price_paise for _, d in lines}
    for did, q in dish_qty.items():
        if q <= 0:
            qty.pop(did, None)
        else:
            qty[did] = q
            if did not in prices:
                dish = await db.get(Dish, did)
                assert dish is not None
                prices[did] = dish.price_paise
    subtotal = sum(prices[d] * q for d, q in qty.items())
    return pricing.compute(subtotal, restaurant.delivery_fee_paise).total_paise


def _check_qty(q: int) -> None:
    if not isinstance(q, int) or q < 1 or q > MAX_QTY:
        raise CommerceError("INVALID_QUANTITY", f"Quantity must be between 1 and {MAX_QTY}.", {"quantity": q})


async def add_item(db: AsyncSession, ctx: UserContext, dish_id: str, quantity: int = 1) -> dict[str, Any]:
    _check_qty(quantity)
    cart = await get_cart(db, ctx.user_id, lock=True)
    dish = await db.get(Dish, (dish_id or "").strip().upper())
    if dish is None:
        raise CommerceError("DISH_NOT_FOUND", f"Dish {dish_id!r} not found.", {"dish_id": dish_id})
    restaurant = await db.get(Restaurant, dish.restaurant_id)
    assert restaurant is not None
    c = ctx.constraints(cart)
    assert_dish_allowed(dish, restaurant, c)
    if cart.items and cart.restaurant_id and cart.restaurant_id != restaurant.id:
        raise CommerceError(
            "CART_RESTAURANT_MISMATCH",
            "Your cart has items from another restaurant. Clear it first to switch.",
            {"cart_restaurant_id": cart.restaurant_id, "dish_restaurant_id": restaurant.id},
        )
    existing = next((i for i in cart.items if i.dish_id == dish.id), None)
    new_qty = (existing.quantity if existing else 0) + quantity
    _check_qty(new_qty)
    if not cart.items:
        cart.restaurant_id = restaurant.id
    total_after = await _bill_after(db, cart, restaurant, {dish.id: new_qty})
    check_total(total_after, c.budget_paise)
    if existing:
        existing.quantity = new_qty
    else:
        cart.items.append(CartItem(dish_id=dish.id, quantity=quantity))
    await _bump(db, cart, "add")
    await db.commit()
    return await compute_view(db, ctx, cart)


async def _find_item(cart: Cart, item_id: str | None, dish_id: str | None) -> CartItem:
    for i in cart.items:
        if (item_id and i.id == item_id) or (dish_id and i.dish_id == dish_id.strip().upper()):
            return i
    raise CommerceError("CART_ITEM_NOT_FOUND", "That item is not in your cart.", {"item_id": item_id, "dish_id": dish_id})


async def update_item(db: AsyncSession, ctx: UserContext, quantity: int, item_id: str | None = None,
                      dish_id: str | None = None) -> dict[str, Any]:
    _check_qty(quantity)
    cart = await get_cart(db, ctx.user_id, lock=True)
    item = await _find_item(cart, item_id, dish_id)
    restaurant = await db.get(Restaurant, cart.restaurant_id)
    dish = await db.get(Dish, item.dish_id)
    assert restaurant is not None and dish is not None
    c = ctx.constraints(cart)
    if quantity > item.quantity:
        assert_dish_allowed(dish, restaurant, c)
        check_total(await _bill_after(db, cart, restaurant, {item.dish_id: quantity}), c.budget_paise)
    item.quantity = quantity
    await _bump(db, cart, "update")
    await db.commit()
    return await compute_view(db, ctx, cart)


async def remove_item(db: AsyncSession, ctx: UserContext, item_id: str | None = None,
                      dish_id: str | None = None) -> dict[str, Any]:
    cart = await get_cart(db, ctx.user_id, lock=True)
    item = await _find_item(cart, item_id, dish_id)
    cart.items.remove(item)
    await db.delete(item)
    if not cart.items:
        cart.restaurant_id = None
    await _bump(db, cart, "remove")
    await db.commit()
    return await compute_view(db, ctx, cart)


async def clear(db: AsyncSession, ctx: UserContext) -> dict[str, Any]:
    cart = await get_cart(db, ctx.user_id, lock=True)
    for i in list(cart.items):
        cart.items.remove(i)
        await db.delete(i)
    cart.restaurant_id = None
    await _bump(db, cart, "clear")
    await db.commit()
    return await compute_view(db, ctx, cart)


async def set_constraints(db: AsyncSession, ctx: UserContext, budget_rupees: float | None = None,
                          max_eta_minutes: int | None = None, clear_budget: bool = False,
                          clear_eta: bool = False) -> dict[str, Any]:
    """Explicit per-session constraints stated by the user (e.g. "keep it under ₹500")."""
    cart = await get_cart(db, ctx.user_id, lock=True)
    if budget_rupees is not None:
        if budget_rupees <= 0 or budget_rupees > 100000:
            raise CommerceError("VALIDATION_ERROR", "Budget must be between ₹1 and ₹1,00,000.")
        cart.session_budget_paise = rupees_to_paise(budget_rupees)
    elif clear_budget:
        cart.session_budget_paise = None
    if max_eta_minutes is not None:
        if max_eta_minutes < 10 or max_eta_minutes > 240:
            raise CommerceError("VALIDATION_ERROR", "Delivery-time limit must be 10-240 minutes.")
        cart.max_eta_minutes = max_eta_minutes
    elif clear_eta:
        cart.max_eta_minutes = None
    await _bump(db, cart, "constraints")
    await db.commit()
    return await compute_view(db, ctx, cart)


async def view(db: AsyncSession, ctx: UserContext) -> dict[str, Any]:
    cart = await get_cart(db, ctx.user_id)
    await db.commit()
    return await compute_view(db, ctx, cart)
