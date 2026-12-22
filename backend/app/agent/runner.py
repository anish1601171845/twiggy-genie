"""Runs one Genie turn: loads state, executes the LangGraph workflow against real MCP tools, persists."""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import select

from app.agent import memory
from app.agent.graph import GRAPH
from app.agent.mcp_client import GenieMCPClient
from app.agent.nodes import Genie
from app.agent.responder import write_reply
from app.database.connection import get_sessionmaker
from app.models import Dish, OrderConfirmation
from app.services import confirmation_service, user_service

log = logging.getLogger("twiggy.agent")
_DISH_VOCAB: list[str] = []


async def _vocab() -> list[str]:
    global _DISH_VOCAB
    if not _DISH_VOCAB:
        async with get_sessionmaker()() as db:
            names = (await db.execute(select(Dish.name).distinct())).scalars().all()
        _DISH_VOCAB = sorted({n.split(" (")[0] for n in names})
    return _DISH_VOCAB


async def run_turn(user_id: str, token: str, message: str, session_id: str | None, action: str | None = None,
                   confirmation_id: str | None = None, language: str | None = None) -> AsyncIterator[tuple[str, dict]]:
    queue: asyncio.Queue[tuple[str, dict] | None] = asyncio.Queue()

    async def emit(event: str, data: dict[str, Any]) -> None:
        await queue.put((event, data))

    async with get_sessionmaker()() as db:
        conv = await memory.get_or_create(db, user_id, session_id)
        profile = await user_service.profile_dict(db, user_id)
        cities = await user_service.known_cities(db)
        conv_id, prior = conv.id, dict(conv.state or {})

    async def approval_code_lookup(cid: str) -> str | None:
        # Server-side lookup for the SAME authenticated user, reached only from the approval gate.
        async with get_sessionmaker()() as db:
            c = await db.get(OrderConfirmation, cid)
            if c is None or c.user_id != user_id:
                return None
            return confirmation_service.approval_code(cid)

    state: dict[str, Any] = {
        **prior, "user_id": user_id, "conversation_id": conv_id, "user_message": message or "",
        "turn_source": "user_button" if action else "user_message", "ui_action": action,
        "ui_confirmation_id": confirmation_id, "ui_language": language, "tool_calls": 0, "errors": [], "cards": [],
        "reply": "", "excluded_allergens": prior.get("excluded_allergens") or [],
        "selected_dish_ids": prior.get("selected_dish_ids") or [],
    }

    async def work() -> None:
        t0 = time.perf_counter()
        final: dict[str, Any] = state
        try:
            async with GenieMCPClient(token) as mcp:
                genie = Genie(mcp, emit, profile, await _vocab(), cities, approval_code_lookup)
                final = await GRAPH.ainvoke(state, {"configurable": {"genie": genie}})
        except Exception as exc:  # LLM/MCP outages must never create orders; report safely
            log.exception("agent turn failed")
            final = {**state, "reply": "Sorry — something went wrong on my side. Nothing was ordered. Please try again."}
            await emit("error", {"code": "AGENT_ERROR", "message": type(exc).__name__})
        draft = final.get("reply") or "…"
        placed = bool(
            final.get("last_order_id") and final.get("last_order_id") != prior.get("last_order_id"))
        written = await write_reply(message, draft, final.get("language") or "en", placed,
                                    bool(final.get("awaiting_confirmation")))
        reply = written.text
        usage = final.setdefault("llm_usage", {"input_tokens": 0, "output_tokens": 0, "calls": 0}) or {}
        if written.source != "template":
            usage["input_tokens"] = usage.get("input_tokens", 0) + written.input_tokens
            usage["output_tokens"] = usage.get("output_tokens", 0) + written.output_tokens
            usage["calls"] = usage.get("calls", 0) + 1
        final["llm_usage"] = usage
        final["reply_source"] = written.source
        final["reply_rejected_reason"] = written.reason
        for i in range(0, len(reply), 48):
            await emit("token", {"text": reply[i:i + 48]})
        data = {"cards": final.get("cards", []), "intent": final.get("current_intent"),
                "tool_calls": final.get("tool_calls", 0), "pending": final.get("pending"),
                "parsed": final.get("parsed"), "errors": final.get("errors", []),
                "llm_usage": final.get("llm_usage"), "reply_source": final.get("reply_source"),
                "reply_rejected_reason": final.get("reply_rejected_reason"), "latency_ms": int((time.perf_counter() - t0) * 1000)}
        async with get_sessionmaker()() as db:
            conv2 = await memory.get_or_create(db, user_id, conv_id)
            await memory.save_turn(db, conv2, message, reply, final, data)
        await emit("message_end", {"session_id": conv_id, "reply": reply, **data})
        await queue.put(None)

    yield "message_start", {"session_id": conv_id}
    task = asyncio.create_task(work())
    try:
        while True:
            item = await queue.get()
            if item is None:
                break
            yield item
    finally:
        if not task.done():
            # Client disconnected: let the turn finish so state stays consistent (no partial orders).
            await asyncio.shield(task)
