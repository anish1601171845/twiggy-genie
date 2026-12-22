"""Bearer authentication + Origin validation in front of the MCP Streamable HTTP app.

Two layers:
  1. This ASGI wrapper rejects unauthenticated requests (401) before the MCP protocol runs,
     and rejects unexpected browser Origins (DNS-rebinding / cross-site protection).
  2. Every tool re-derives the user from the *current request's* Authorization header
     (tools.py), so identity is per-request even if a client reuses an Mcp-Session-Id.
"""
from __future__ import annotations

import json

from starlette.types import ASGIApp, Receive, Scope, Send

from app.auth.jwt import bearer_from_header, decode_access_token
from app.config import get_settings
from app.errors import CommerceError


def _allowed_origins() -> set[str]:
    s = get_settings()
    extra = [o.strip() for o in s.mcp_allowed_origins.split(",") if o.strip()]
    return set(s.cors_origin_list) | set(extra)


class MCPAuthGate:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        origin = headers.get("origin")
        if origin and origin not in _allowed_origins():
            await _reply(send, 403, {"error": {"code": "FORBIDDEN", "message": "Origin not allowed."}})
            return
        cors = _cors_headers(origin)
        if scope.get("method") == "OPTIONS":
            await send({"type": "http.response.start", "status": 204, "headers": cors})
            await send({"type": "http.response.body", "body": b""})
            return
        try:
            claims = decode_access_token(bearer_from_header(headers.get("authorization")))
        except CommerceError as exc:
            await _reply(send, 401, exc.to_dict(), {"www-authenticate": 'Bearer realm="twiggy-mcp"',
                                                    **{k.decode(): v.decode() for k, v in cors}})
            return
        scope.setdefault("state", {})["user_id"] = claims["sub"]
        # Route /mcp -> inner app path "/"
        inner = dict(scope)
        inner["path"] = "/"
        inner["raw_path"] = b"/"
        if not cors:
            await self.app(inner, receive, send)
            return

        async def send_cors(message):  # type: ignore[no-untyped-def]
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + cors
            await send(message)
        await self.app(inner, receive, send_cors)


def _cors_headers(origin: str | None) -> list[tuple[bytes, bytes]]:
    if not origin or origin not in _allowed_origins():
        return []
    return [(b"access-control-allow-origin", origin.encode()), (b"vary", b"Origin"),
            (b"access-control-allow-headers", b"authorization, content-type, accept, mcp-protocol-version, mcp-session-id"),
            (b"access-control-allow-methods", b"POST, GET, DELETE, OPTIONS"),
            (b"access-control-expose-headers", b"mcp-session-id")]


async def _reply(send: Send, status: int, body: dict, extra: dict[str, str] | None = None) -> None:
    data = json.dumps(body).encode()
    hdrs = [(b"content-type", b"application/json"), (b"content-length", str(len(data)).encode())]
    for k, v in (extra or {}).items():
        hdrs.append((k.encode(), v.encode()))
    await send({"type": "http.response.start", "status": status, "headers": hdrs})
    await send({"type": "http.response.body", "body": data})
