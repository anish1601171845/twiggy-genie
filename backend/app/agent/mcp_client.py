"""MCP client adapter: Genie calls the REAL /mcp endpoint over Streamable HTTP with the user's own token.

Genie therefore has exactly the same capabilities and guardrails as any external MCP client.
"""
from __future__ import annotations

import asyncio
import json
import time
from contextlib import AsyncExitStack
from dataclasses import dataclass
from typing import Any

from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

from app.config import get_settings

# Tools the ordinary agent loop may call. place_order and approve_high_value_order are deliberately
# excluded: they are only reachable through the approval gate (nodes.confirm_node).
AGENT_LOOP_TOOLS = frozenset({
    "search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "track_order", "cancel_order",
    "update_cart_item", "remove_from_cart", "clear_cart", "get_order_history", "get_preferences", "recommend_meals",
    "set_order_constraints",
})
GATED_TOOLS = frozenset({"place_order", "approve_high_value_order"})
NON_IDEMPOTENT = frozenset({"add_to_cart", "place_order", "cancel_order", "preview_order", "approve_high_value_order"})


@dataclass
class ToolOutcome:
    name: str
    ok: bool
    data: dict[str, Any]
    error: dict[str, Any] | None
    duration_ms: int


class ToolBudgetExceeded(Exception):
    pass


class GenieMCPClient:
    def __init__(self, token: str, url: str | None = None, max_calls: int | None = None) -> None:
        s = get_settings()
        self.url = url or s.mcp_url
        self.token = token
        self.max_calls = max_calls or s.agent_max_tool_calls
        self.timeout = s.agent_tool_timeout_seconds
        self.calls = 0
        self._stack: AsyncExitStack | None = None
        self._client: Client | None = None

    async def __aenter__(self) -> GenieMCPClient:
        self._stack = AsyncExitStack()
        http = create_mcp_http_client(headers={"Authorization": f"Bearer {self.token}"})
        transport = streamable_http_client(self.url, http_client=http)
        self._client = await self._stack.enter_async_context(Client(transport))
        return self

    async def __aexit__(self, *exc: Any) -> None:
        if self._stack:
            await self._stack.aclose()

    async def list_tool_names(self) -> list[str]:
        assert self._client
        return [t.name for t in (await self._client.list_tools()).tools]

    async def call(self, name: str, args: dict[str, Any] | None = None, *, gated: bool = False) -> ToolOutcome:
        if name in GATED_TOOLS and not gated:
            raise PermissionError(f"{name} is only callable through the approval gate")
        if name not in AGENT_LOOP_TOOLS and name not in GATED_TOOLS:
            raise PermissionError(f"unknown tool {name}")
        if self.calls >= self.max_calls:
            raise ToolBudgetExceeded(f"tool-call limit {self.max_calls} reached")
        assert self._client
        args = {k: v for k, v in (args or {}).items() if v is not None}
        attempts = 1 if name in NON_IDEMPOTENT else 2  # never blindly retry non-idempotent tools
        last_exc: Exception | None = None
        for _ in range(attempts):
            self.calls += 1
            t0 = time.perf_counter()
            try:
                r = await asyncio.wait_for(self._client.call_tool(name, args), timeout=self.timeout)
            except (TimeoutError, OSError) as exc:
                last_exc = exc
                continue
            ms = int((time.perf_counter() - t0) * 1000)
            if r.is_error:
                text = "".join(getattr(c, "text", "") for c in r.content)
                try:
                    err = json.loads(text[text.index("{"):]).get("error", {})
                except (ValueError, AttributeError):
                    err = {"code": "TOOL_ERROR", "message": text[:300]}
                return ToolOutcome(name, False, {}, err, ms)
            return ToolOutcome(name, True, dict(r.structured_content or {}), None, ms)
        return ToolOutcome(name, False, {}, {"code": "TOOL_UNAVAILABLE", "message": str(last_exc)}, 0)
