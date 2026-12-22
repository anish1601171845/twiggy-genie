"""Conversation persistence (sessions, messages, agent state). Isolated per user."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.state import PERSISTED_KEYS
from app.errors import CommerceError
from app.models import ConversationMessage, ConversationSession

MAX_CONTEXT_MESSAGES = 12


async def get_or_create(db: AsyncSession, user_id: str, session_id: str | None) -> ConversationSession:
    if session_id:
        s = await db.get(ConversationSession, session_id)
        if s is None or s.user_id != user_id:
            raise CommerceError("NOT_FOUND", "Conversation not found.")
        return s
    s = ConversationSession(user_id=user_id, state={})
    db.add(s)
    await db.commit()
    return s


async def save_turn(db: AsyncSession, conv: ConversationSession, user_text: str, reply: str,
                    state: dict[str, Any], data: dict[str, Any]) -> None:
    if user_text:
        db.add(ConversationMessage(session_id=conv.id, role="user", content=user_text[:2000]))
    db.add(ConversationMessage(session_id=conv.id, role="assistant", content=reply, data=data))
    msgs = (state.get("messages") or []) + [{"role": "user", "content": user_text[:300]},
                                            {"role": "assistant", "content": reply[:300]}]
    persisted = {k: state.get(k) for k in PERSISTED_KEYS}
    persisted["messages"] = msgs[-MAX_CONTEXT_MESSAGES:]
    conv.state = persisted
    if conv.title == "New chat" and user_text:
        conv.title = user_text[:60]
    await db.commit()


async def list_sessions(db: AsyncSession, user_id: str) -> list[dict[str, Any]]:
    rows = (await db.execute(select(ConversationSession).where(ConversationSession.user_id == user_id)
                             .order_by(ConversationSession.updated_at.desc()).limit(50))).scalars().all()
    return [{"session_id": r.id, "title": r.title, "updated_at": r.updated_at.isoformat()} for r in rows]


async def get_session(db: AsyncSession, user_id: str, session_id: str) -> dict[str, Any]:
    conv = await get_or_create(db, user_id, session_id)
    msgs = (await db.execute(select(ConversationMessage).where(ConversationMessage.session_id == conv.id)
                             .order_by(ConversationMessage.id))).scalars().all()
    st = conv.state or {}
    return {"session_id": conv.id, "title": conv.title,
            "pending": st.get("pending"), "awaiting_confirmation": st.get("awaiting_confirmation", False),
            "messages": [{"role": m.role, "content": m.content, "data": m.data,
                          "at": m.created_at.isoformat()} for m in msgs]}
