"""Registration, login, refresh rotation, profile and evaluation users."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import create_access_token
from app.auth.passwords import hash_password, verify_password
from app.config import get_settings
from app.errors import CommerceError
from app.guardrails import allergens as allergen_rules
from app.guardrails import diet as diet_rules
from app.models import Address, Cart, RefreshToken, Restaurant, User, UserProfile
from app.utils.clock import now_utc
from app.utils.money import paise_to_rupees, rupees_to_paise


async def known_cities(db: AsyncSession) -> list[str]:
    return sorted((await db.execute(select(Restaurant.city).distinct())).scalars().all())


async def normalize_city(db: AsyncSession, city: str | None) -> str | None:
    if city is None:
        return None
    for c in await known_cities(db):
        if c.lower() == city.strip().lower() or (c == "Bengaluru" and city.strip().lower() == "bangalore"):
            return c
    raise CommerceError("VALIDATION_ERROR", f"Unsupported city {city!r}.", {"supported": await known_cities(db)})


async def city_centre(db: AsyncSession, city: str) -> tuple[float, float]:
    """Deterministic demo location: centroid of the city's restaurants (clearly labelled)."""
    lat, lng = (await db.execute(select(func.avg(Restaurant.latitude), func.avg(Restaurant.longitude))
                                 .where(Restaurant.city == city))).one()
    return round(float(lat), 5), round(float(lng), 5)


def _validate_profile_fields(diet: str | None, allergens: list[str] | None, budget: float | None) -> tuple[str | None, list[str] | None]:
    nd = None
    if diet is not None:
        nd = diet_rules.normalize_user_diet(diet)
        if nd is None:
            raise CommerceError("VALIDATION_ERROR", f"diet must be one of {diet_rules.USER_DIETS}.")
    na = None
    if allergens is not None:
        if len(allergens) > 20:
            raise CommerceError("VALIDATION_ERROR", "Too many allergens.")
        na, unknown = allergen_rules.normalize_list(allergens)
        # Unrecognized allergens are KEPT (lower-cased). They are outside the dataset vocabulary, so every
        # dish returns ALLERGEN_INFORMATION_UNKNOWN for them: strictest safe behaviour, never silently dropped.
        na = sorted(set(na) | {u.strip().lower()[:40] for u in unknown if u.strip()})
    if budget is not None and not (0 < budget <= 100000):
        raise CommerceError("VALIDATION_ERROR", "budget must be between 1 and 100000 rupees.")
    return nd, na


async def _ensure_address(db: AsyncSession, user_id: str, city: str) -> None:
    exists = (await db.execute(select(Address).where(Address.user_id == user_id, Address.city == city))).scalars().first()
    if exists:
        return
    lat, lng = await city_centre(db, city)
    has_default = (await db.execute(select(Address).where(Address.user_id == user_id, Address.is_default.is_(True)))).scalars().first()
    db.add(Address(user_id=user_id, label="Demo city centre", line1=f"{city} city centre (demo location)", city=city,
                   latitude=lat, longitude=lng, is_default=has_default is None, is_fallback=True))


async def create_user(db: AsyncSession, *, email: str | None, password: str | None, name: str = "",
                      diet: str = "nonveg", allergens: list[str] | None = None, city: str | None = None,
                      budget: float | None = None, spice: str | None = None, eval_user: bool = False) -> User:
    nd, na = _validate_profile_fields(diet, allergens or [], budget)
    ncity = await normalize_city(db, city) if city else None
    if email:
        email = email.strip().lower()
        if (await db.execute(select(User).where(User.email == email))).scalars().first():
            raise CommerceError("VALIDATION_ERROR", "An account with this email already exists.")
    user = User(email=email, password_hash=hash_password(password) if password else None, display_name=name[:120],
                is_eval_user=eval_user)
    db.add(user)
    await db.flush()
    db.add(UserProfile(user_id=user.id, city=ncity, diet=nd or "nonveg", allergens=na or [],
                       default_budget_paise=rupees_to_paise(budget) if budget else None, spice_preference=spice))
    db.add(Cart(user_id=user.id))
    if ncity:
        await _ensure_address(db, user.id, ncity)
    await db.commit()
    return user


async def issue_tokens(db: AsyncSession, user: User, family: str | None = None) -> dict[str, Any]:
    s = get_settings()
    raw = secrets.token_urlsafe(48)
    db.add(RefreshToken(user_id=user.id, token_hash=hashlib.sha256(raw.encode()).hexdigest(),
                        expires_at=now_utc() + timedelta(days=s.refresh_token_expire_days),
                        family=family or secrets.token_urlsafe(12)))
    await db.commit()
    return {"access_token": create_access_token(user.id), "refresh_token": raw, "token_type": "bearer",
            "expires_in": s.access_token_expire_minutes * 60, "user_id": user.id}


async def login(db: AsyncSession, email: str, password: str) -> dict[str, Any]:
    user = (await db.execute(select(User).where(User.email == email.strip().lower()))).scalars().first()
    if user is None or not verify_password(password, user.password_hash):
        raise CommerceError("UNAUTHORIZED", "Invalid email or password.")
    return await issue_tokens(db, user)


async def refresh(db: AsyncSession, raw: str) -> dict[str, Any]:
    h = hashlib.sha256((raw or "").encode()).hexdigest()
    rt = (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == h).with_for_update())).scalars().first()
    if rt is None:
        raise CommerceError("UNAUTHORIZED", "Invalid refresh token.")
    exp = rt.expires_at if rt.expires_at.tzinfo else rt.expires_at.replace(tzinfo=now_utc().tzinfo)
    if rt.revoked_at is not None:
        # Reuse of a rotated token: revoke the whole family (theft detection).
        for t in (await db.execute(select(RefreshToken).where(RefreshToken.family == rt.family))).scalars():
            t.revoked_at = t.revoked_at or now_utc()
        await db.commit()
        raise CommerceError("UNAUTHORIZED", "Refresh token reuse detected; please sign in again.")
    if exp < now_utc():
        raise CommerceError("UNAUTHORIZED", "Refresh token expired.")
    rt.revoked_at = now_utc()
    user = await db.get(User, rt.user_id)
    assert user is not None
    return await issue_tokens(db, user, family=rt.family)


async def logout(db: AsyncSession, raw: str | None, user_id: str) -> None:
    if raw:
        h = hashlib.sha256(raw.encode()).hexdigest()
        rt = (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == h,
                                                          RefreshToken.user_id == user_id))).scalars().first()
        if rt:
            for t in (await db.execute(select(RefreshToken).where(RefreshToken.family == rt.family))).scalars():
                t.revoked_at = t.revoked_at or now_utc()
            await db.commit()


async def profile_dict(db: AsyncSession, user_id: str) -> dict[str, Any]:
    user = await db.get(User, user_id)
    p = await db.get(UserProfile, user_id)
    assert user is not None and p is not None
    addrs = (await db.execute(select(Address).where(Address.user_id == user_id).order_by(Address.created_at))).scalars().all()
    return {
        "user_id": user.id, "email": user.email, "name": user.display_name, "city": p.city, "diet": p.diet,
        "allergens": p.allergens, "default_budget": paise_to_rupees(p.default_budget_paise) if p.default_budget_paise else None,
        "spice_preference": p.spice_preference, "language": p.language, "profile_revision": p.revision,
        "addresses": [{"address_id": a.id, "label": a.label, "line1": a.line1, "city": a.city,
                       "latitude": a.latitude, "longitude": a.longitude, "is_default": a.is_default,
                       "is_demo_location": a.is_fallback} for a in addrs],
    }


async def update_profile(db: AsyncSession, user_id: str, data: dict[str, Any]) -> dict[str, Any]:
    """Explicit authenticated profile edit. Bumps revision so outstanding previews are invalidated."""
    p = await db.get(UserProfile, user_id, with_for_update=True)
    assert p is not None
    nd, na = _validate_profile_fields(data.get("diet"), data.get("allergens"), data.get("default_budget"))
    changed = False
    if nd is not None and nd != p.diet:
        p.diet, changed = nd, True
    if na is not None and na != p.allergens:
        p.allergens, changed = na, True
    if "default_budget" in data:
        nb = rupees_to_paise(data["default_budget"]) if data["default_budget"] else None
        if nb != p.default_budget_paise:
            p.default_budget_paise, changed = nb, True
    if "city" in data and data["city"]:
        nc = await normalize_city(db, data["city"])
        if nc != p.city:
            p.city, changed = nc, True
            await _ensure_address(db, user_id, nc)  # type: ignore[arg-type]
    for k in ("spice_preference", "language"):
        if k in data and data[k] is not None:
            setattr(p, k, data[k])
    if "name" in data and data["name"] is not None:
        u = await db.get(User, user_id)
        assert u is not None
        u.display_name = str(data["name"])[:120]
    if changed:
        p.revision += 1
    await db.commit()
    return await profile_dict(db, user_id)


async def add_address(db: AsyncSession, user_id: str, label: str, line1: str, city: str,
                      latitude: float | None, longitude: float | None, make_default: bool) -> dict[str, Any]:
    nc = await normalize_city(db, city)
    assert nc is not None
    if latitude is None or longitude is None:
        latitude, longitude = await city_centre(db, nc)
    if make_default:
        for a in (await db.execute(select(Address).where(Address.user_id == user_id))).scalars():
            a.is_default = False
    db.add(Address(user_id=user_id, label=label[:40], line1=line1[:255], city=nc, latitude=latitude,
                   longitude=longitude, is_default=make_default))
    await db.commit()
    return await profile_dict(db, user_id)


async def set_default_address(db: AsyncSession, user_id: str, address_id: str) -> dict[str, Any]:
    rows = (await db.execute(select(Address).where(Address.user_id == user_id))).scalars().all()
    if not any(a.id == address_id for a in rows):
        raise CommerceError("NOT_FOUND", "Address not found.")
    for a in rows:
        a.is_default = a.id == address_id
    await db.commit()
    return await profile_dict(db, user_id)


async def create_eval_user(db: AsyncSession, diet: str, allergens: list[str], city: str, budget: float) -> str:
    user = await create_user(db, email=None, password=None, name="Evaluation user", diet=diet,
                             allergens=allergens, city=city, budget=budget, eval_user=True)
    return create_access_token(user.id, minutes=get_settings().eval_token_expire_minutes, scope="eval")
