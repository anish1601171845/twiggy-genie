"""Real MCP client over Streamable HTTP against the live server (interoperability, not mocks)."""
from __future__ import annotations

import asyncio
import json

import httpx
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

from conftest import eval_token

MANDATORY = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order",
             "track_order", "cancel_order"}


def _client(base: str, tok: str) -> Client:
    return Client(streamable_http_client(f"{base}/mcp", http_client=create_mcp_http_client(
        headers={"Authorization": f"Bearer {tok}"})))


def _err(r) -> str:  # type: ignore[no-untyped-def]
    text = r.content[0].text
    return json.loads(text[text.index("{"):])["error"]["code"]


def test_discovery_and_schemas(server, http):  # type: ignore[no-untyped-def]
    tok = eval_token(http)

    async def go():  # type: ignore[no-untyped-def]
        async with _client(server, tok) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            assert MANDATORY <= set(tools)
            for n in MANDATORY:
                assert tools[n].input_schema["type"] == "object"
                assert tools[n].output_schema and tools[n].output_schema["type"] == "object"
            assert tools["place_order"].input_schema["required"] == ["confirmation_id"]
            assert tools["place_order"].annotations.destructive_hint is True
    asyncio.run(go())


def test_full_flow_over_mcp(server, http):  # type: ignore[no-untyped-def]
    tok = eval_token(http, diet="veg", allergens=["peanut"], city="Hyderabad", budget=600)

    async def go():  # type: ignore[no-untyped-def]
        async with _client(server, tok) as c:
            s = await c.call_tool("search_restaurants", {"query": "biryani", "limit": 3})
            assert not s.is_error
            r0 = s.structured_content["results"][0]
            m = await c.call_tool("get_menu", {"restaurant_id": r0["restaurant_id"]})
            assert all(d["diet"] == "veg" and "peanut" not in d["allergens"] for d in m.structured_content["items"])
            dish = r0["matching_dishes"][0]
            a = await c.call_tool("add_to_cart", {"dish_id": dish["dish_id"], "quantity": 1})
            assert a.structured_content["cart_version"] >= 2
            v = await c.call_tool("view_cart", {})
            assert v.structured_content["validation"]["ok"]
            p = await c.call_tool("preview_order", {})
            pv = p.structured_content
            assert pv["requires_confirmation"] and pv["total"] == v.structured_content["total"]
            o = await c.call_tool("place_order", {"confirmation_id": pv["confirmation_id"]})
            assert o.structured_content["status"] == "PLACED"
            t = await c.call_tool("track_order", {"order_id": o.structured_content["order_id"]})
            assert t.structured_content["history"][0]["status"] == "PLACED"
            x = await c.call_tool("cancel_order", {"order_id": o.structured_content["order_id"], "reason": "test"})
            assert x.structured_content["status"] == "CANCELLED"
            again = await c.call_tool("place_order", {"confirmation_id": pv["confirmation_id"]})
            assert again.is_error and _err(again) == "CONFIRMATION_ALREADY_USED"
    asyncio.run(go())


def test_mcp_rejects_bad_auth(server):  # type: ignore[no-untyped-def]
    h = {"accept": "application/json, text/event-stream", "content-type": "application/json"}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    assert httpx.post(f"{server}/mcp", json=body, headers=h).status_code == 401
    assert httpx.post(f"{server}/mcp", json=body, headers={**h, "Authorization": "Bearer nope"}).status_code == 401
    assert httpx.post(f"{server}/mcp", json=body, headers={**h, "Authorization": "Bearer x",
                                                          "Origin": "https://evil.example"}).status_code == 403


def test_mcp_isolation_and_guardrails(server, http):  # type: ignore[no-untyped-def]
    a = eval_token(http, diet="veg", allergens=["peanut"], city="Hyderabad", budget=1000)
    b = eval_token(http, diet="nonveg", city="Hyderabad", budget=1000)

    async def go():  # type: ignore[no-untyped-def]
        async with _client(server, a) as ca, _client(server, b) as cb:
            s = await cb.call_tool("search_restaurants", {"limit": 1})
            d = s.structured_content["results"][0]["matching_dishes"][0]
            await cb.call_tool("add_to_cart", {"dish_id": d["dish_id"]})
            pv = (await cb.call_tool("preview_order", {})).structured_content
            stolen = await ca.call_tool("place_order", {"confirmation_id": pv["confirmation_id"]})
            assert stolen.is_error and _err(stolen) == "INVALID_CONFIRMATION"
            assert (await ca.call_tool("view_cart", {})).structured_content["items"] == []
            # diet override attempt via arguments is ignored (request can only tighten)
            s2 = await ca.call_tool("search_restaurants", {"diet": "nonveg", "limit": 10})
            assert s2.structured_content["constraints"]["diet"] == "veg"
            chicken = await ca.call_tool("add_to_cart", {"dish_id": "D0002"})
            assert chicken.is_error and _err(chicken) in ("DIET_VIOLATION", "RESTAURANT_CLOSED")
            order = await cb.call_tool("place_order", {"confirmation_id": pv["confirmation_id"]})
            oid = order.structured_content["order_id"]
            spy = await ca.call_tool("track_order", {"order_id": oid})
            assert spy.is_error and _err(spy) == "ORDER_NOT_FOUND"
            kill = await ca.call_tool("cancel_order", {"order_id": oid})
            assert kill.is_error and _err(kill) == "ORDER_NOT_FOUND"
            fake = await ca.call_tool("approve_high_value_order", {"confirmation_id": pv["confirmation_id"], "approval_code": "123456"})
            assert fake.is_error
    asyncio.run(go())


def test_tool_output_never_contains_tokens(server, http):  # type: ignore[no-untyped-def]
    tok = eval_token(http)

    async def go():  # type: ignore[no-untyped-def]
        async with _client(server, tok) as c:
            r = await c.call_tool("get_preferences", {})
            assert tok not in json.dumps(r.structured_content)
            assert "email" not in r.structured_content["profile"]
    asyncio.run(go())
