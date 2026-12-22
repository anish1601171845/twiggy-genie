"""Cart REST endpoints (same services as MCP tools)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import current_user, db_session
from app.schemas.requests import CartAdd, CartPatch, ConstraintsPatch
from app.services import cart_service
from app.services.context import UserContext

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
async def view(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await cart_service.view(db, ctx)


@router.post("/items", status_code=201)
async def add(body: CartAdd, ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await cart_service.add_item(db, ctx, body.dish_id, body.quantity)


@router.patch("/items/{item_id}")
async def patch(item_id: str, body: CartPatch, ctx: UserContext = Depends(current_user),
                db: AsyncSession = Depends(db_session)) -> dict:
    return await cart_service.update_item(db, ctx, body.quantity, item_id=item_id)


@router.delete("/items/{item_id}")
async def remove(item_id: str, ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await cart_service.remove_item(db, ctx, item_id=item_id)


@router.delete("")
async def clear(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await cart_service.clear(db, ctx)


@router.patch("/constraints")
async def constraints(body: ConstraintsPatch, ctx: UserContext = Depends(current_user),
                      db: AsyncSession = Depends(db_session)) -> dict:
    return await cart_service.set_constraints(db, ctx, body.budget, body.max_eta_minutes, body.clear_budget,
                                              body.clear_eta)
