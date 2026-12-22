"""Pure-ASGI security middleware: security headers, request ids, body-size limit, safe access logs.

Pure ASGI (not BaseHTTPMiddleware) so SSE / Streamable HTTP responses stream without buffering.
"""
from __future__ import annotations

import json
import logging
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

log = logging.getLogger("twiggy.http")
MAX_BODY = 64 * 1024
SEC_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"geolocation=(), camera=()"),
    (b"strict-transport-security", b"max-age=31536000; includeSubDomains"),
]


class SecurityMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        cl = headers.get(b"content-length", b"")
        if cl.isdigit() and int(cl) > MAX_BODY:
            body = json.dumps({"error": {"code": "VALIDATION_ERROR", "message": "Request too large."}}).encode()
            await send({"type": "http.response.start", "status": 413,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
            return
        rid = headers.get(b"x-request-id", b"").decode()[:64] or uuid.uuid4().hex[:16]
        start = time.perf_counter()
        status = {"code": 0}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                hs = list(message.get("headers", []))
                names = {k.lower() for k, _ in hs}
                hs.append((b"x-request-id", rid.encode()))
                hs.extend(h for h in SEC_HEADERS if h[0] not in names)
                if b"cache-control" not in names:
                    hs.append((b"cache-control", b"no-store"))
                message["headers"] = hs
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            # Path + status + latency only: never query strings, bodies or Authorization headers.
            log.info("request id=%s method=%s path=%s status=%s ms=%d", rid, scope.get("method"), scope.get("path"),
                     status["code"], int((time.perf_counter() - start) * 1000))
