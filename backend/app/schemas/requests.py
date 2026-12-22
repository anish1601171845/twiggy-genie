"""Request bodies for the REST API (validated, size-bounded)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvalTokenRequest(BaseModel):
    """Evaluator contract. Lenient on extra fields / casing so valid profiles are never rejected."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str = Field(min_length=2, max_length=64)
    budget: float = Field(gt=0, le=100000)

    @field_validator("diet", mode="before")
    @classmethod
    def _diet_lower(cls, v: object) -> object:
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("allergens", mode="before")
    @classmethod
    def _allergens_list(cls, v: object) -> object:
        if v is None:
            return []
        if isinstance(v, str):
            return [a for a in v.replace(";", ",").split(",") if a.strip()]
        return v


class RegisterRequest(Strict):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str = Field(default="", max_length=120)
    city: str | None = Field(default=None, max_length=64)
    diet: Diet = "nonveg"
    allergens: list[str] = Field(default_factory=list, max_length=20)
    default_budget: float | None = Field(default=None, gt=0, le=100000)
    spice_preference: Literal["low", "medium", "high"] | None = None


class LoginRequest(Strict):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(Strict):
    refresh_token: str = Field(min_length=10, max_length=200)


class LogoutRequest(Strict):
    refresh_token: str | None = Field(default=None, max_length=200)


class ProfilePatch(Strict):
    name: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=64)
    diet: Diet | None = None
    allergens: list[str] | None = Field(default=None, max_length=20)
    default_budget: float | None = Field(default=None, gt=0, le=100000)
    spice_preference: Literal["low", "medium", "high"] | None = None
    language: Literal["en", "hi", "hinglish", "te"] | None = None


class AddressCreate(Strict):
    label: str = Field(default="Home", max_length=40)
    line1: str = Field(min_length=3, max_length=255)
    city: str = Field(max_length=64)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    make_default: bool = True


class CartAdd(Strict):
    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=20)


class CartPatch(Strict):
    quantity: int = Field(ge=1, le=20)


class ConstraintsPatch(Strict):
    budget: float | None = Field(default=None, gt=0, le=100000)
    max_eta_minutes: int | None = Field(default=None, ge=10, le=240)
    clear_budget: bool = False
    clear_eta: bool = False


class PlaceRequest(Strict):
    confirmation_id: str = Field(min_length=10, max_length=128)


class HighValueApproval(Strict):
    approval_code: str = Field(pattern=r"^\d{6}$")


class CancelRequest(Strict):
    reason: str | None = Field(default=None, max_length=300)


class ChatRequest(Strict):
    message: str = Field(default="", max_length=2000)
    session_id: str | None = Field(default=None, max_length=40)
    # Explicit UI actions from the authenticated human (buttons)
    action: Literal["approve", "reject", "approve_high_value"] | None = None
    confirmation_id: str | None = Field(default=None, max_length=128)
    language: Literal["en", "hi", "hinglish", "te"] | None = None


class GroupCreate(Strict):
    restaurant_id: str = Field(max_length=16)
    ttl_minutes: int = Field(default=60, ge=5, le=240)


class GroupJoin(Strict):
    invite_token: str = Field(min_length=10, max_length=100)
    display_name: str = Field(default="Guest", max_length=60)


class GroupItems(Strict):
    items: list[CartAdd] = Field(max_length=20)
