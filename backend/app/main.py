"""FastAPI application: REST API + MCP (/mcp) + SSE + in-process simulator."""
from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select, text

from app.api import auth, carts, chat, events, groups, orders, profile, restaurants
from app.api import eval as eval_api
from app.api import metrics as metrics_api
from app.config import get_settings
from app.database.connection import get_engine, get_sessionmaker
from app.errors import CommerceError
from app.mcp_server.server import build_mcp_asgi, mcp_server
from app.models import Dish
from app.security.headers import SecurityMiddleware
from app.simulator import worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    s = get_settings()
    sim_task = None
    if s.run_simulator_in_process and s.order_simulation_mode != "off":
        sim_task = asyncio.create_task(worker.run_forever())
    async with mcp_server.session_manager.run():
        yield
    if sim_task:
        sim_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await sim_task


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="Twiggy Genie API", version="1.0.0", lifespan=lifespan,
                  docs_url="/docs" if s.app_env != "production" else None, redoc_url=None)
    app.add_middleware(
        CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Last-Event-ID", "Mcp-Session-Id", "Mcp-Protocol-Version",
                       "X-Request-Id"],
        expose_headers=["Mcp-Session-Id", "X-Request-Id"],
    )

    @app.exception_handler(CommerceError)
    async def commerce_error(_: Request, exc: CommerceError) -> JSONResponse:
        return JSONResponse(exc.to_dict(), status_code=exc.http_status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [".".join(str(p) for p in e["loc"]) + f": {e['msg']}" for e in exc.errors()][:10]
        return JSONResponse(CommerceError("VALIDATION_ERROR", "Invalid request.", {"fields": fields}).to_dict(), 422)

    for r in (auth, profile, restaurants, carts, orders, chat, events, eval_api, groups, metrics_api):
        app.include_router(r.router)

    @app.get("/health", tags=["ops"])
    async def health() -> dict:
        return {"status": "ok"}

    @app.get("/ready", tags=["ops"])
    async def ready() -> JSONResponse:
        try:
            async with get_sessionmaker()() as db:
                await db.execute(text("SELECT 1"))
                n = (await db.execute(select(func.count()).select_from(Dish))).scalar_one()
        except Exception as exc:  # pragma: no cover
            return JSONResponse({"status": "not_ready", "database": str(type(exc).__name__)}, 503)
        ok = n > 0
        return JSONResponse({"status": "ready" if ok else "not_ready", "dishes": n, "database": get_engine().dialect.name,
                             "simulator": worker.state, "eval_endpoint": get_settings().enable_eval_endpoint},
                            200 if ok else 503)

    return app


class Router:
    """Top-level ASGI router: exact ``/mcp`` -> MCP Streamable HTTP app; everything else -> FastAPI.

    Both are wrapped by the security middleware. Avoids a ``/mcp`` -> ``/mcp/`` redirect.
    """

    def __init__(self, api: FastAPI) -> None:
        self.api = api
        self.mcp = build_mcp_asgi()

    async def __call__(self, scope, receive, send):  # type: ignore[no-untyped-def]
        if scope["type"] == "http" and scope["path"].rstrip("/") == "/mcp":
            await self.mcp(scope, receive, send)
        else:
            await self.api(scope, receive, send)


fastapi_app = create_app()
app = SecurityMiddleware(Router(fastapi_app))
