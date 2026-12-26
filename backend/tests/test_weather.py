"""Weather suggestions: classification, graceful failure, caching (no real network)."""
import httpx
import pytest

from app.services import weather_service as ws


@pytest.mark.parametrize("temp,precip,code,want", [
    (26, 2.0, 61, "rain"), (24, 0, 95, "rain"), (36, 0, 0, "hot"), (15, 0, 1, "cold"), (27, 0, 2, "pleasant"),
])
def test_classify(temp, precip, code, want):
    assert ws.classify(temp, precip, code) == want


@pytest.fixture
def enabled(monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "weather_enabled", True)
    ws._CACHE.clear()
    yield
    ws._CACHE.clear()


def _patch(monkeypatch, handler):
    real = httpx.AsyncClient
    monkeypatch.setattr(ws.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(handler), **kw))


async def test_live_rain_and_cache(monkeypatch, enabled):
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(200, json={"current": {"temperature_2m": 24.3, "precipitation": 1.2, "weather_code": 63}})
    _patch(monkeypatch, handler)
    a = await ws.current("Hyderabad")
    b = await ws.current("hyderabad")
    assert a == b == {"condition": "rain", "temp_c": 24.3, "source": "open-meteo"}
    assert len(calls) == 1


async def test_failure_degrades_to_none(monkeypatch, enabled):
    _patch(monkeypatch, lambda req: httpx.Response(503))
    assert await ws.current("Mumbai") is None
    assert await ws.current("Atlantis") is None
    assert await ws.current(None) is None
