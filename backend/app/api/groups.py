"""Group ordering endpoints (bonus)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import current_user, db_session
from app.schemas.requests import GroupCreate, GroupItems, GroupJoin
from app.services import group_service
from app.services.context import UserContext

router = APIRouter(prefix="/api/groups", tags=["groups"])


@router.post("", status_code=201)
async def create(body: GroupCreate, ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await group_service.create(db, ctx, body.restaurant_id, body.ttl_minutes)


@router.post("/join")
async def join(body: GroupJoin, ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await group_service.join(db, ctx, body.invite_token, body.display_name)


@router.get("/{group_id}")
async def view(group_id: str, ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await group_service.view(db, ctx, group_id)


@router.put("/{group_id}/items")
async def items(group_id: str, body: GroupItems, ctx: UserContext = Depends(current_user),
                db: AsyncSession = Depends(db_session)) -> dict:
    return await group_service.set_items(db, ctx, group_id, [i.model_dump() for i in body.items])


@router.post("/{group_id}/checkout")
async def checkout(group_id: str, ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await group_service.checkout(db, ctx, group_id)
