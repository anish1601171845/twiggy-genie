"""M1 authentication endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import current_user, db_session
from app.schemas.requests import LoginRequest, LogoutRequest, RefreshRequest, RegisterRequest
from app.security.rate_limit import RateLimiter
from app.services import user_service
from app.services.context import UserContext

router = APIRouter(prefix="/api/auth", tags=["auth"])
_login_limiter = RateLimiter(20, 60)


@router.post("/register", status_code=201)
async def register(body: RegisterRequest, db: AsyncSession = Depends(db_session)) -> dict:
    user = await user_service.create_user(
        db, email=body.email, password=body.password, name=body.name, diet=body.diet, allergens=body.allergens,
        city=body.city, budget=body.default_budget, spice=body.spice_preference)
    return await user_service.issue_tokens(db, user)


@router.post("/login")
async def login(body: LoginRequest, db: AsyncSession = Depends(db_session)) -> dict:
    _login_limiter.check(body.email.lower())
    return await user_service.login(db, body.email, body.password)


@router.post("/refresh")
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(db_session)) -> dict:
    return await user_service.refresh(db, body.refresh_token)


@router.post("/logout")
async def logout(body: LogoutRequest, ctx: UserContext = Depends(current_user),
                 db: AsyncSession = Depends(db_session)) -> dict:
    await user_service.logout(db, body.refresh_token, ctx.user_id)
    return {"ok": True}
