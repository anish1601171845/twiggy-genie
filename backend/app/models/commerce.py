from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, TimestampMixin, new_id, utcnow


class Cart(Base, TimestampMixin):
    """One active cart per user (enforced by unique user_id)."""

    __tablename__ = "carts"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("cart"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True)
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    # A budget the user stated in the current conversation (stricter than profile default)
    session_budget_paise: Mapped[int | None] = mapped_column(Integer)
    max_eta_minutes: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    items: Mapped[list[CartItem]] = relationship(
        back_populates="cart", cascade="all, delete-orphan", lazy="selectin", order_by="CartItem.created_at"
    )


class CartItem(Base, TimestampMixin):
    __tablename__ = "cart_items"
    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 20", name="qty_range"),
        UniqueConstraint("cart_id", "dish_id", name="uq_cart_items_cart_dish"),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ci"))
    cart_id: Mapped[str] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"), index=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"))
    quantity: Mapped[int] = mapped_column(Integer)

    cart: Mapped[Cart] = relationship(back_populates="items")


class OrderConfirmation(Base, TimestampMixin):
    """Server-side preview record. Proves a validated preview exists, NOT human consent."""

    __tablename__ = "order_confirmations"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # secrets.token_urlsafe(32)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    cart_id: Mapped[str] = mapped_column(ForeignKey("carts.id", ondelete="CASCADE"))
    cart_version: Mapped[int] = mapped_column(Integer)
    cart_fingerprint: Mapped[str] = mapped_column(String(64))
    total_paise: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    address_id: Mapped[str | None] = mapped_column(String(40))
    address_fingerprint: Mapped[str] = mapped_column(String(64))
    profile_revision: Mapped[int] = mapped_column(Integer)
    constraints: Mapped[dict] = mapped_column(JSON, default=dict)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requires_high_value_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    high_value_approval_code_hash: Mapped[str | None] = mapped_column(String(128))
    high_value_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    order_id: Mapped[str | None] = mapped_column(String(40))


class Order(Base, TimestampMixin):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("total_paise >= 0", name="total_nonneg"),
        Index("ix_orders_user_created", "user_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ord"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # UNIQUE: one confirmation can produce at most one order (replay / double-submit protection)
    confirmation_id: Mapped[str] = mapped_column(ForeignKey("order_confirmations.id"), unique=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    restaurant_name: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(24), default="PLACED", index=True)
    subtotal_paise: Mapped[int] = mapped_column(Integer)
    delivery_fee_paise: Mapped[int] = mapped_column(Integer)
    platform_fee_paise: Mapped[int] = mapped_column(Integer)
    tax_paise: Mapped[int] = mapped_column(Integer)
    total_paise: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    delivery_address: Mapped[dict] = mapped_column(JSON, default=dict)
    eta_minutes: Mapped[int] = mapped_column(Integer)
    eta_details: Mapped[dict] = mapped_column(JSON, default=dict)
    next_transition_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    items: Mapped[list[OrderItem]] = relationship(lazy="selectin", cascade="all, delete-orphan")


class OrderItem(Base):
    """Immutable snapshot of what was ordered, at the price confirmed."""

    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity >= 1", name="qty_pos"),)
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("oi"))
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    dish_id: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(160))
    diet: Mapped[str] = mapped_column(String(10))
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list)
    unit_price_paise: Mapped[int] = mapped_column(Integer)
    quantity: Mapped[int] = mapped_column(Integer)
    line_total_paise: Mapped[int] = mapped_column(Integer)


class OrderStatusEvent(Base, TimestampMixin):
    __tablename__ = "order_status_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(24))
    message: Mapped[str] = mapped_column(Text, default="")
