"""Order preview/placement/tracking REST endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import current_user, db_session
from app.schemas.requests import CancelRequest, HighValueApproval, PlaceRequest
from app.services import confirmation_service, order_service
from app.services.context import UserContext

router = APIRouter(prefix="/api", tags=["orders"])


@router.post("/orders/preview")
async def preview(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return await confirmation_service.preview(db, ctx)


@router.post("/orders/place", status_code=201)
async def place(body: PlaceRequest, ctx: UserContext = Depends(current_user),
                db: AsyncSession = Depends(db_session)) -> dict:
    return await order_service.place(db, ctx, body.confirmation_id)


@router.get("/orders")
async def list_orders(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return {"orders": await order_service.history(db, ctx, 50)}


@router.get("/orders/{order_id}")
async def get_order(order_id: str, ctx: UserContext = Depends(current_user),
                    db: AsyncSession = Depends(db_session)) -> dict:
    return await order_service.track(db, ctx, order_id)


@router.post("/orders/{order_id}/cancel")
async def cancel(order_id: str, body: CancelRequest | None = None, ctx: UserContext = Depends(current_user),
                 db: AsyncSession = Depends(db_session)) -> dict:
    return await order_service.cancel(db, ctx, order_id, body.reason if body else None)


@router.post("/orders/{order_id}/reorder")
async def reorder(order_id: str, ctx: UserContext = Depends(current_user),
                  db: AsyncSession = Depends(db_session)) -> dict:
    return await order_service.reorder_items(db, ctx, order_id)


@router.get("/confirmations/pending-approvals")
async def pending(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    """Shown in the authenticated web app: approval codes for >₹2,000 previews (never exposed via MCP)."""
    return {"pending": await confirmation_service.pending_high_value(db, ctx)}


@router.post("/confirmations/{confirmation_id}/high-value-approval")
async def approve_hv(confirmation_id: str, body: HighValueApproval, ctx: UserContext = Depends(current_user),
                     db: AsyncSession = Depends(db_session)) -> dict:
    return await confirmation_service.approve_high_value(db, ctx, confirmation_id, body.approval_code)
