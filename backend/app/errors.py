"""Structured commerce errors shared by REST and MCP."""
from __future__ import annotations

from typing import Any

RECOVERY: dict[str, str] = {
    "DIET_VIOLATION": "Choose a dish compatible with your diet.",
    "ALLERGEN_VIOLATION": "Choose a dish that does not contain your declared allergens.",
    "ALLERGEN_INFORMATION_UNKNOWN": "Choose a dish whose allergen information covers your allergens.",
    "BUDGET_EXCEEDED": "Reduce quantity, choose a cheaper dish, or explicitly raise your budget.",
    "ETA_EXCEEDED": "Choose a closer restaurant or explicitly relax your delivery-time limit.",
    "RESTAURANT_CLOSED": "Choose a restaurant that is open now.",
    "DISH_UNAVAILABLE": "Choose another dish.",
    "DISH_NOT_FOUND": "Search again and use a dish_id from the results.",
    "RESTAURANT_NOT_FOUND": "Search again and use a restaurant_id from the results.",
    "CART_RESTAURANT_MISMATCH": "Clear the cart before ordering from a different restaurant.",
    "CART_EMPTY": "Add at least one dish before previewing.",
    "CART_ITEM_NOT_FOUND": "View the cart and use an item_id from it.",
    "INVALID_QUANTITY": "Use a quantity between 1 and 20.",
    "INVALID_CONFIRMATION": "Call preview_order to obtain a new confirmation.",
    "CONFIRMATION_EXPIRED": "Call preview_order again; confirmations expire after a few minutes.",
    "CONFIRMATION_ALREADY_USED": "This confirmation already produced an order; track that order instead.",
    "CART_CHANGED": "The cart changed after preview. Call preview_order again and re-confirm.",
    "PROFILE_CHANGED": "Your profile or address changed after preview. Preview again.",
    "PRICE_CHANGED": "Prices or fees changed after preview. Preview again.",
    "HIGH_VALUE_APPROVAL_REQUIRED": "Orders above ₹2,000 need an extra approval from the account holder.",
    "INVALID_APPROVAL_CODE": "Enter the approval code shown in the Twiggy app.",
    "ORDER_NOT_FOUND": "Check the order id with get_order_history.",
    "ORDER_NOT_CANCELLABLE": "Orders can be cancelled only before they are out for delivery.",
    "UNAUTHORIZED": "Sign in again.",
    "VALIDATION_ERROR": "Fix the request fields.",
    "NOT_FOUND": "Check the identifier.",
    "RATE_LIMITED": "Slow down and retry shortly.",
    "GROUP_CLOSED": "The group order is no longer open.",
    "FORBIDDEN": "You are not allowed to do that.",
}

HTTP_STATUS: dict[str, int] = {
    "UNAUTHORIZED": 401,
    "FORBIDDEN": 403,
    "ORDER_NOT_FOUND": 404,
    "DISH_NOT_FOUND": 404,
    "RESTAURANT_NOT_FOUND": 404,
    "CART_ITEM_NOT_FOUND": 404,
    "NOT_FOUND": 404,
    "INVALID_CONFIRMATION": 404,
    "CONFIRMATION_ALREADY_USED": 409,
    "CART_CHANGED": 409,
    "PROFILE_CHANGED": 409,
    "PRICE_CHANGED": 409,
    "CONFIRMATION_EXPIRED": 410,
    "RATE_LIMITED": 429,
    "HIGH_VALUE_APPROVAL_REQUIRED": 428,
}


class CommerceError(Exception):
    def __init__(self, code: str, message: str, metadata: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.metadata = metadata or {}

    @property
    def http_status(self) -> int:
        return HTTP_STATUS.get(self.code, 422)

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "metadata": self.metadata,
                "recovery": RECOVERY.get(self.code, ""),
            }
        }
