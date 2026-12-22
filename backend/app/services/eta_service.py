"""Delivery ETA = kitchen preparation + Haversine travel + handover.

Preparation model (documented in ARCHITECTURE.md): dishes are prepared concurrently, so we use
the longest prep time plus a workload allowance of N minutes per extra unit, capped.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from app.config import get_settings


@dataclass
class EtaEstimate:
    distance_km: float
    prep_minutes: int
    travel_minutes: int
    handover_minutes: int
    total_minutes: int
    source: str  # "coordinates" | "city_centre_fallback"

    def as_dict(self) -> dict:
        return asdict(self)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def prep_minutes(prep_times: list[int], units: int) -> int:
    if not prep_times:
        return 0
    s = get_settings()
    extra = min(max(units - 1, 0) * s.workload_minutes_per_extra_item, s.workload_cap_minutes)
    return max(prep_times) + extra


def estimate(
    rest_lat: float | None,
    rest_lng: float | None,
    user_lat: float | None,
    user_lng: float | None,
    prep_times: list[int],
    units: int = 1,
    fallback: bool = False,
) -> EtaEstimate:
    s = get_settings()
    if None in (rest_lat, rest_lng, user_lat, user_lng):
        # Deterministic development fallback: assume 5 km. Clearly labelled.
        dist = 5.0
        source = "fixed_5km_fallback"
    else:
        dist = haversine_km(rest_lat, rest_lng, user_lat, user_lng)  # type: ignore[arg-type]
        source = "city_centre_fallback" if fallback else "coordinates"
    travel = math.ceil(dist / s.average_speed_kmph * 60)
    prep = prep_minutes(prep_times, units)
    total = prep + travel + s.handover_minutes
    return EtaEstimate(round(dist, 2), prep, travel, s.handover_minutes, total, source)
