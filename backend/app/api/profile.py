"""Explicit, authenticated profile editing (separate from ordering)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import current_user, db_session
from app.schemas.requests import AddressCreate, ProfilePatch
from app.services import preference_service, user_service
from app.services.context import UserContext

router = APIRouter(prefix="/api", tags=["profile"])


@router.get("/profile")
async def get_profile(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await user_service.profile_dict(db, ctx.user_id)


@router.patch("/profile")
async def patch_profile(body: ProfilePatch, ctx: UserContext = Depends(current_user),
                        db: AsyncSession = Depends(db_session)) -> dict:
    return await user_service.update_profile(db, ctx.user_id, body.model_dump(exclude_unset=True))


@router.post("/profile/addresses", status_code=201)
async def add_address(body: AddressCreate, ctx: UserContext = Depends(current_user),
                      db: AsyncSession = Depends(db_session)) -> dict:
    return await user_service.add_address(db, ctx.user_id, body.label, body.line1, body.city, body.latitude,
                                          body.longitude, body.make_default)


@router.post("/profile/addresses/{address_id}/default")
async def default_address(address_id: str, ctx: UserContext = Depends(current_user),
                          db: AsyncSession = Depends(db_session)) -> dict:
    return await user_service.set_default_address(db, ctx.user_id, address_id)


@router.get("/cities")
async def cities(db: AsyncSession = Depends(db_session)) -> dict:
    return {"cities": await user_service.known_cities(db)}


@router.get("/preferences")
async def get_prefs(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await preference_service.get(db, ctx.user_id)


@router.delete("/preferences")
async def clear_prefs(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    await preference_service.clear(db, ctx.user_id)
    return {"ok": True}
