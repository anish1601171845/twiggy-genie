from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin, new_id


class GroupOrder(Base, TimestampMixin):
    __tablename__ = "group_orders"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("grp"))
    host_user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    invite_token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="OPEN")  # OPEN|LOCKED|PLACED|CANCELLED
    version: Mapped[int] = mapped_column(Integer, default=1)
    order_id: Mapped[str | None] = mapped_column(String(40))


class GroupOrderMember(Base, TimestampMixin):
    __tablename__ = "group_order_members"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_group_order_members_group_user"),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("gm"))
    group_id: Mapped[str] = mapped_column(ForeignKey("group_orders.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    display_name: Mapped[str] = mapped_column(String(60), default="Guest")
    # [{"dish_id": "D0001", "quantity": 1}]
    items: Mapped[list[dict]] = mapped_column(JSON, default=list)
