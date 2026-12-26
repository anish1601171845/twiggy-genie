"""Live weather for suggestions via Open-Meteo (free, no API key).

Weather only nudges ranking; it never bypasses diet/allergen/budget guardrails.
Any failure (network, timeout, unknown city) degrades to None, so suggestions
still work on time of day alone. Results are cached per city for 15 minutes.
"""
from __future__ import annotations

import logging
import time

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)

CITY_COORDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "chennai": (13.0827, 80.2707),
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "mumbai": (19.0760, 72.8777),
    "pune": (18.5204, 73.8567),
}
VALID = {"rain", "hot", "cold", "pleasant"}
_CACHE: dict[str, tuple[float, dict]] = {}
TTL_SECONDS = 900
URL = "https://api.open-meteo.com/v1/forecast"


def classify(temp_c: float, precip_mm: float, code: int) -> str:
    """WMO weather codes 51-67, 80-82, 95-99 are rain/drizzle/thunderstorm."""
    if precip_mm > 0.1 or 51 <= code <= 67 or 80 <= code <= 82 or code >= 95:
        return "rain"
    if temp_c >= 33:
        return "hot"
    if temp_c <= 18:
        return "cold"
    return "pleasant"


async def current(city: str | None) -> dict | None:
    """Return {"condition", "temp_c", "source"} or None if unavailable."""
    if not city or not get_settings().weather_enabled:
        return None
    key = city.strip().lower()
    coords = CITY_COORDS.get(key)
    if not coords:
        return None
    hit = _CACHE.get(key)
    if hit and time.monotonic() - hit[0] < TTL_SECONDS:
        return hit[1]
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(URL, params={
                "latitude": coords[0], "longitude": coords[1],
                "current": "temperature_2m,precipitation,weather_code", "timezone": "Asia/Kolkata",
            })
            resp.raise_for_status()
            cur = resp.json()["current"]
        temp = float(cur["temperature_2m"])
        out = {"condition": classify(temp, float(cur.get("precipitation") or 0), int(cur.get("weather_code") or 0)),
               "temp_c": round(temp, 1), "source": "open-meteo"}
    except Exception as exc:  # noqa: BLE001 - weather is best-effort
        log.warning("weather lookup failed for %s: %s", key, type(exc).__name__)
        return None
    _CACHE[key] = (time.monotonic(), out)
    return out
