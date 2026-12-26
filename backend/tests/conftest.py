"""Test fixtures: a real PostgreSQL test database, migrated + seeded, and a live uvicorn server so MCP
tests use the actual Streamable HTTP transport (no mocks)."""
from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

PORT = int(os.environ.get("TEST_PORT", "8766"))
os.environ.setdefault("TEST_DATABASE_URL", "postgresql+asyncpg://twiggy:twiggy@localhost:5432/twiggy_test")
os.environ.update({
    "APP_ENV": "test",
    "DATABASE_URL": os.environ["TEST_DATABASE_URL"],
    "JWT_SECRET": "test-secret-0123456789-0123456789-abcdef",
    "DEMO_CLOCK": "13:00",
    "LLM_PROVIDER": "none",
    "WEATHER_ENABLED": "false",
    "ORDER_SIMULATION_MODE": "demo",
    "RUN_SIMULATOR_IN_PROCESS": "false",
    "MCP_URL": f"http://127.0.0.1:{PORT}/mcp",
    "ENABLE_EVAL_ENDPOINT": "true",
    "EVAL_RATE_LIMIT_PER_MINUTE": "100000",
})
BACKEND = Path(__file__).resolve().parents[1]
BASE = f"http://127.0.0.1:{PORT}"


def _raw_pg_url() -> str:
    return os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")


def db_exec(sql: str, *args):  # type: ignore[no-untyped-def]
    import asyncpg

    async def go():  # type: ignore[no-untyped-def]
        conn = await asyncpg.connect(_raw_pg_url())
        try:
            if sql.strip().lower().startswith("select"):
                return await conn.fetch(sql, *args)
            return await conn.execute(sql, *args)
        finally:
            await conn.close()
    return asyncio.run(go())


@pytest.fixture(scope="session", autouse=True)
def database() -> None:
    db_exec("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    env = {**os.environ}
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True,
                   capture_output=True)
    subprocess.run([sys.executable, "-m", "scripts.seed_database"], cwd=BACKEND, env=env, check=True,
                   capture_output=True)


@pytest.fixture(scope="session")
def server(database):  # type: ignore[no-untyped-def]
    import uvicorn

    from app.main import app
    config = uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning", lifespan="on")
    srv = uvicorn.Server(config)
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=0.2):
                break
        except OSError:
            time.sleep(0.1)
    yield BASE
    srv.should_exit = True
    t.join(timeout=5)


@pytest.fixture()
def http(server):  # type: ignore[no-untyped-def]
    with httpx.Client(base_url=server, timeout=60) as c:
        yield c


def eval_token(http: httpx.Client, diet: str = "veg", allergens: list[str] | None = None, city: str = "Hyderabad",
               budget: float = 1000) -> str:
    r = http.post("/api/eval/token", json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def auth(tok: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {tok}"}
