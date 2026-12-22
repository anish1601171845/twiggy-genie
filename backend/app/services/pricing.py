"""Bill computation in integer paise.

total = subtotal + delivery_fee + platform_fee + tax, tax = GST_RATE * subtotal (half-up).
The dataset has no fee columns; fees are derived from price_band (see datasets/README.md).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from app.config import get_settings
from app.utils.money import paise_to_rupees, percent_bps


@dataclass
class Bill:
    subtotal_paise: int
    delivery_fee_paise: int
    platform_fee_paise: int
    tax_paise: int
    total_paise: int
    currency: str = "INR"

    def as_dict(self) -> dict:
        d = asdict(self)
        d.update(
            {
                "subtotal": paise_to_rupees(self.subtotal_paise),
                "delivery_fee": paise_to_rupees(self.delivery_fee_paise),
                "platform_fee": paise_to_rupees(self.platform_fee_paise),
                "tax": paise_to_rupees(self.tax_paise),
                "total": paise_to_rupees(self.total_paise),
            }
        )
        return d


def compute(subtotal_paise: int, delivery_fee_paise: int) -> Bill:
    s = get_settings()
    if subtotal_paise == 0:
        return Bill(0, 0, 0, 0, 0)
    tax = percent_bps(subtotal_paise, s.gst_rate_bps)
    platform = s.platform_fee_paise
    total = subtotal_paise + delivery_fee_paise + platform + tax
    return Bill(subtotal_paise, delivery_fee_paise, platform, tax, total)


def delivery_fee_for_band(band: int) -> int:
    fees = get_settings().delivery_fee_by_band
    return fees.get(band, max(fees.values()))
