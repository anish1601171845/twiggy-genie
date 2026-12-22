"""Authenticated live order tracking over SSE (G3). Supports Last-Event-ID resume."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.database.connection import get_sessionmaker
from app.dependencies import current_user, db_session
from app.events.sse import SSE_HEADERS, sse
from app.models import Order, OrderStatusEvent
from app.services import order_service
from app.services.context import UserContext
from app.simulator.lifecycle import TERMINAL

router = APIRouter(prefix="/api", tags=["events"])


@router.get("/orders/{order_id}/events")
async def order_events(order_id: str, request: Request, ctx: UserContext = Depends(current_user),
                       db=Depends(db_session), last_event_id: str | None = Header(default=None)) -> StreamingResponse:
    await order_service.get_owned(db, ctx, order_id)  # ownership check BEFORE streaming
    start_after = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0

    async def gen():
        last = start_after
        idle = 0
        while True:
            if await request.is_disconnected():
                return
            async with get_sessionmaker()() as s:
                rows = (await s.execute(select(OrderStatusEvent).where(
                    OrderStatusEvent.order_id == order_id, OrderStatusEvent.id > last)
                    .order_by(OrderStatusEvent.id))).scalars().all()
                status = (await s.execute(select(Order.status).where(Order.id == order_id))).scalar_one()
            for e in rows:
                last = e.id
                yield sse("order_status", {"order_id": order_id, "status": e.status, "message": e.message,
                                           "timestamp": e.created_at.isoformat()}, e.id)
            if status in TERMINAL and not rows:
                yield sse("end", {"order_id": order_id, "status": status})
                return
            idle += 1
            if idle % 15 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(1.0)

    return StreamingResponse(gen(), media_type="text/event-stream", headers=SSE_HEADERS)
