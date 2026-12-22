"""Loads the authenticated user's context. Identity always comes from the verified token."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import CommerceError
from app.guardrails.budget import effective_budget
from app.guardrails.policy import ActiveConstraints
from app.models import Address, Cart, User, UserProfile


@dataclass
class UserContext:
    user: User
    profile: UserProfile
    address: Address | None

    @property
    def user_id(self) -> str:
        return self.user.id

    def constraints(self, cart: Cart | None = None) -> ActiveConstraints:
        return ActiveConstraints(
            diet=self.profile.diet,
            allergens=list(self.profile.allergens or []),
            budget_paise=effective_budget(self.profile.default_budget_paise, cart.session_budget_paise if cart else None),
            max_eta_minutes=cart.max_eta_minutes if cart else None,
        )


async def load_context(db: AsyncSession, user_id: str) -> UserContext:
    user = await db.get(User, user_id)
    if user is None or not user.is_active:
        raise CommerceError("UNAUTHORIZED", "Unknown or inactive user.")
    profile = await db.get(UserProfile, user_id)
    if profile is None:
        profile = UserProfile(user_id=user_id)
        db.add(profile)
        await db.flush()
    addr = (
        await db.execute(
            select(Address).where(Address.user_id == user_id).order_by(Address.is_default.desc(), Address.created_at)
        )
    ).scalars().first()
    return UserContext(user=user, profile=profile, address=addr)
