"""Money helpers. All arithmetic is integer paise; rupees only at the edges."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def rupees_to_paise(value: int | float | str | Decimal) -> int:
    return int((Decimal(str(value)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def paise_to_rupees(paise: int) -> float:
    """For display / JSON only. Two-decimal exact representation of integer paise."""
    return float(Decimal(paise) / 100)


def percent_bps(amount_paise: int, bps: int) -> int:
    """amount * bps / 10000, rounded half-up, integer arithmetic only."""
    return (amount_paise * bps + 5000) // 10000


def fmt_inr(paise: int) -> str:
    rupees = Decimal(paise) / 100
    return f"₹{rupees:,.2f}".replace(".00", "")
