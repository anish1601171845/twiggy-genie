"""Secure server-side order confirmation engine.

A confirmation binds: user, cart id+version+content fingerprint, final total+currency, delivery
address, profile revision, active constraints, expiry, consumption and high-value approval state.
It proves that a valid preview exists. It does NOT prove a human said yes (see SECURITY.md).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import CommerceError
from app.models import Address, Cart, OrderConfirmation, SecurityEvent
from app.services import cart_service
from app.services.context import UserContext
from app.utils.clock import now_utc
from app.utils.money import fmt_inr, paise_to_rupees


def cart_fingerprint(view: dict[str, Any]) -> str:
    payload = {
        "restaurant": (view.get("restaurant") or {}).get("restaurant_id"),
        "items": sorted((i["dish_id"], i["quantity"], i["unit_price_paise"]) for i in view["items"]),
        "bill": view["bill"]["total_paise"],
        "fees": [view["bill"]["delivery_fee_paise"], view["bill"]["platform_fee_paise"], view["bill"]["tax_paise"]],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def address_fingerprint(a: Address | None) -> str:
    if a is None:
        return "none"
    return hashlib.sha256(f"{a.id}|{a.line1}|{a.city}|{a.latitude}|{a.longitude}".encode()).hexdigest()


def approval_code(confirmation_id: str) -> str:
    """6-digit code derived with HMAC; displayed only through the authenticated web app/REST."""
    mac = hmac.new(get_settings().jwt_secret.encode(), f"hv:{confirmation_id}".encode(), hashlib.sha256)
    return f"{int(mac.hexdigest(), 16) % 1_000_000:06d}"


def _address_dict(a: Address | None) -> dict[str, Any] | None:
    if a is None:
        return None
    return {"address_id": a.id, "label": a.label, "line1": a.line1, "city": a.city,
            "is_demo_city_centre": a.is_fallback}


def raise_first_problem(view: dict[str, Any]) -> None:
    probs = view["validation"]["problems"]
    if probs:
        p = probs[0]
        raise CommerceError(p["code"], f"Cart cannot be ordered: {p.get('reason')}", {"problems": probs})


async def preview(db: AsyncSession, ctx: UserContext) -> dict[str, Any]:
    s = get_settings()
    cart = await cart_service.get_cart(db, ctx.user_id, lock=True)
    view = await cart_service.compute_view(db, ctx, cart)
    if not view["items"]:
        raise CommerceError("CART_EMPTY", "Your cart is empty.")
    raise_first_problem(view)
    if ctx.address is None:
        raise CommerceError("VALIDATION_ERROR", "Add a delivery address before previewing.")
    now = now_utc()
    # A new preview supersedes older unconsumed ones for this cart.
    await db.execute(
        update(OrderConfirmation)
        .where(OrderConfirmation.cart_id == cart.id, OrderConfirmation.consumed_at.is_(None),
               OrderConfirmation.superseded_at.is_(None))
        .values(superseded_at=now)
    )
    total = view["bill"]["total_paise"]
    hv = total > s.high_value_threshold_paise
    conf = OrderConfirmation(
        id=secrets.token_urlsafe(32),
        user_id=ctx.user_id,
        cart_id=cart.id,
        cart_version=cart.version,
        cart_fingerprint=cart_fingerprint(view),
        total_paise=total,
        currency="INR",
        address_id=ctx.address.id,
        address_fingerprint=address_fingerprint(ctx.address),
        profile_revision=ctx.profile.revision,
        constraints=view["constraints"],
        snapshot={"items": view["items"], "bill": view["bill"], "eta": view["eta"], "restaurant": view["restaurant"]},
        expires_at=now + timedelta(seconds=s.confirmation_ttl_seconds),
        requires_high_value_approval=hv,
    )
    if hv:
        conf.high_value_approval_code_hash = hashlib.sha256(approval_code(conf.id).encode()).hexdigest()
    db.add(conf)
    await db.commit()
    return {
        "confirmation_id": conf.id,
        "cart_version": cart.version,
        "total": paise_to_rupees(total),
        "total_paise": total,
        "currency": "INR",
        "expires_at": conf.expires_at.isoformat(),
        "requires_confirmation": True,
        "requires_high_value_confirmation": hv,
        "cart": view,
        "delivery_address": _address_dict(ctx.address),
        "estimated_delivery_minutes": (view["eta"] or {}).get("total_minutes"),
        "summary": f"{view['item_count']} item(s) from {view['restaurant']['name']}, total {fmt_inr(total)}"
        + (f", arriving in about {view['eta']['total_minutes']} min" if view["eta"] else ""),
        "notice": "Show this preview to the user and place the order only after they explicitly approve it."
        + (" Orders above ₹2,000 also need the account holder's approval code from the Twiggy app." if hv else ""),
    }


async def load_for_user(db: AsyncSession, ctx: UserContext, confirmation_id: str, lock: bool) -> OrderConfirmation:
    if not confirmation_id or len(confirmation_id) > 128:
        raise CommerceError("INVALID_CONFIRMATION", "Unknown confirmation.")
    q = select(OrderConfirmation).where(OrderConfirmation.id == confirmation_id)
    if lock:
        q = q.with_for_update()
    conf = (await db.execute(q)).scalars().first()
    if conf is None or conf.user_id != ctx.user_id:
        if conf is not None:
            db.add(SecurityEvent(user_id=ctx.user_id, kind="cross_user_confirmation",
                                 detail="Attempt to use another user's confirmation"))
            await db.commit()
        # Same error either way: no existence oracle across users.
        raise CommerceError("INVALID_CONFIRMATION", "Unknown confirmation.")
    return conf


async def approve_high_value(db: AsyncSession, ctx: UserContext, confirmation_id: str, code: str) -> dict[str, Any]:
    conf = await load_for_user(db, ctx, confirmation_id, lock=True)
    if not conf.requires_high_value_approval:
        return {"confirmation_id": conf.id, "approved": True, "required": False}
    if conf.consumed_at or conf.superseded_at:
        raise CommerceError("CART_CHANGED" if conf.superseded_at else "CONFIRMATION_ALREADY_USED",
                            "This preview is no longer active.")
    if now_utc() > conf.expires_at.replace(tzinfo=conf.expires_at.tzinfo or now_utc().tzinfo):
        raise CommerceError("CONFIRMATION_EXPIRED", "This preview expired.")
    supplied = hashlib.sha256((code or "").strip().encode()).hexdigest()
    if not conf.high_value_approval_code_hash or not hmac.compare_digest(supplied, conf.high_value_approval_code_hash):
        db.add(SecurityEvent(user_id=ctx.user_id, kind="bad_high_value_code", detail=conf.id[:8]))
        await db.commit()
        raise CommerceError("INVALID_APPROVAL_CODE", "That approval code is not valid for this preview.")
    conf.high_value_approved_at = now_utc()
    await db.commit()
    return {"confirmation_id": conf.id, "approved": True, "required": True, "total": paise_to_rupees(conf.total_paise)}


async def pending_high_value(db: AsyncSession, ctx: UserContext) -> list[dict[str, Any]]:
    """Authenticated web-app/REST only: the human sees the code here (not exposed over MCP)."""
    now = now_utc()
    rows = (await db.execute(
        select(OrderConfirmation).where(
            OrderConfirmation.user_id == ctx.user_id,
            OrderConfirmation.requires_high_value_approval.is_(True),
            OrderConfirmation.consumed_at.is_(None),
            OrderConfirmation.superseded_at.is_(None),
            OrderConfirmation.high_value_approved_at.is_(None),
        )
    )).scalars().all()
    out = []
    for c in rows:
        exp = c.expires_at if c.expires_at.tzinfo else c.expires_at.replace(tzinfo=now.tzinfo)
        if exp < now:
            continue
        out.append({"confirmation_id": c.id, "total": paise_to_rupees(c.total_paise),
                    "restaurant": (c.snapshot.get("restaurant") or {}).get("name"),
                    "approval_code": approval_code(c.id), "expires_at": exp.isoformat()})
    return out


async def cart_for(db: AsyncSession, conf: OrderConfirmation) -> Cart:
    cart = (await db.execute(select(Cart).where(Cart.id == conf.cart_id).with_for_update())).scalars().first()
    if cart is None:
        raise CommerceError("CART_CHANGED", "The cart for this preview no longer exists.")
    return cart
