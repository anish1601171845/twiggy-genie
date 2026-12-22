"""Automated evaluation token contract: POST /api/eval/token (exact shape, do not rename)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.dependencies import db_session
from app.errors import CommerceError
from app.schemas.requests import EvalTokenRequest
from app.security.rate_limit import RateLimiter
from app.services import user_service

router = APIRouter(tags=["evaluation"])
_limiter: RateLimiter | None = None


@router.post("/api/eval/token")
async def eval_token(body: EvalTokenRequest, request: Request, db: AsyncSession = Depends(db_session)) -> dict:
    global _limiter
    s = get_settings()
    if not s.enable_eval_endpoint:
        raise CommerceError("NOT_FOUND", "Not found.")
    if _limiter is None:
        _limiter = RateLimiter(s.eval_rate_limit_per_minute, 60)
    _limiter.check(request.client.host if request.client else "unknown")
    token = await user_service.create_eval_user(db, body.diet, body.allergens, body.city, body.budget)
    return {"token": token}
