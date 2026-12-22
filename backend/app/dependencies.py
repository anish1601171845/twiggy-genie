"""FastAPI dependencies: authenticated user context derived ONLY from the bearer token."""
from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.jwt import decode_access_token
from app.database.connection import get_db
from app.errors import CommerceError
from app.services.context import UserContext, load_context

# Declares a Bearer security scheme so Swagger shows "Authorize" and actually sends the header.
bearer_scheme = HTTPBearer(auto_error=False, description="Paste the token only (without 'Bearer ').")


async def db_session() -> AsyncIterator[AsyncSession]:
    async for s in get_db():
        yield s


def current_token(creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> str:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise CommerceError("UNAUTHORIZED", "Missing bearer token.")
    if len(creds.credentials) > 4096:
        raise CommerceError("UNAUTHORIZED", "Invalid bearer token.")
    return creds.credentials


async def current_user(
    request: Request, token: str = Depends(current_token), db: AsyncSession = Depends(db_session)
) -> UserContext:
    claims = decode_access_token(token)
    ctx = await load_context(db, claims["sub"])
    request.state.user_id = ctx.user_id
    return ctx
