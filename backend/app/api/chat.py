"""Genie chat: POST /api/chat streams SSE (message_start, token, tool_start, tool_result, cart_updated,
order_preview, confirmation_required, order_placed, error, message_end). Send ``Accept: application/json``
to receive one JSON object instead."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent import memory
from app.agent.runner import run_turn
from app.dependencies import current_token, current_user, db_session
from app.events.sse import SSE_HEADERS, sse
from app.schemas.requests import ChatRequest
from app.security.rate_limit import RateLimiter
from app.services.context import UserContext

router = APIRouter(prefix="/api/chat", tags=["chat"])
_limiter = RateLimiter(60, 60)


@router.post("")
async def chat(body: ChatRequest, request: Request, ctx: UserContext = Depends(current_user),
               token: str = Depends(current_token)):
    _limiter.check(ctx.user_id)
    gen = run_turn(ctx.user_id, token, body.message, body.session_id, body.action, body.confirmation_id, body.language)
    if "text/event-stream" in request.headers.get("accept", ""):
        async def stream():
            async for event, data in gen:
                yield sse(event, data)
        return StreamingResponse(stream(), media_type="text/event-stream", headers=SSE_HEADERS)
    events, final = [], {}
    async for event, data in gen:
        if event != "token":
            events.append({"event": event, "data": data})
        if event == "message_end":
            final = data
    return JSONResponse({**final, "events": events})


@router.get("/sessions")
async def sessions(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    return {"sessions": await memory.list_sessions(db, ctx.user_id)}


@router.get("/sessions/{session_id}")
async def session(session_id: str, ctx: UserContext = Depends(current_user),
                  db: AsyncSession = Depends(db_session)) -> dict:
    return await memory.get_session(db, ctx.user_id, session_id)
