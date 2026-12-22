from __future__ import annotations

from sqlalchemy import JSON, Boolean, CheckConstraint, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, TimestampMixin


class Restaurant(Base, TimestampMixin):
    """Catalogue restaurant. ``id`` preserves the official dataset id (e.g. R001)."""

    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(64), index=True)
    cuisine: Mapped[str] = mapped_column(String(64), index=True)
    # Untrusted free text. Never sent to the LLM as instructions; see guardrails/injection.py
    description: Mapped[str] = mapped_column(Text, default="")
    description_flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    rating: Mapped[float | None] = mapped_column(Float)
    opening_time: Mapped[str] = mapped_column(String(5))  # HH:MM Asia/Kolkata
    closing_time: Mapped[str] = mapped_column(String(5))
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)
    price_band: Mapped[int] = mapped_column(Integer, default=2)
    delivery_fee_paise: Mapped[int] = mapped_column(Integer, default=3000)
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Kolkata")
    source: Mapped[str] = mapped_column(String(64), default="official:restaurants.csv")


class Dish(Base, TimestampMixin):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("price_paise >= 0", name="price_nonneg"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="spice_range"),
        Index("ix_dishes_restaurant_available", "restaurant_id", "is_available"),
        Index("ix_dishes_price", "price_paise"),
    )
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    diet: Mapped[str] = mapped_column(String(10))  # veg|egg|nonveg  (dataset veg_type)
    jain_friendly: Mapped[bool] = mapped_column(Boolean, default=False)
    spice_level: Mapped[int] = mapped_column(Integer, default=0)
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list)
    # declared | none_declared | unknown
    allergen_information_status: Mapped[str] = mapped_column(String(16), default="declared")
    price_paise: Mapped[int] = mapped_column(Integer)
    prep_time_minutes: Mapped[int] = mapped_column(Integer)
    rating: Mapped[float | None] = mapped_column(Float)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str] = mapped_column(String(64), default="official:dishes.csv")
