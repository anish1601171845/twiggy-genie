"""Restart-safe order lifecycle simulator.

Schedules live in the database (orders.next_transition_at), so a restarted worker simply picks up
due transitions. Row locks (FOR UPDATE SKIP LOCKED on PostgreSQL) make concurrent workers and
concurrent user cancellations safe. Run in-process (RUN_SIMULATOR_IN_PROCESS=true) or standalone:

    python -m app.simulator.worker
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy import select

from app.config import get_settings
from app.database.connection import get_sessionmaker
from app.models import Order, OrderStatusEvent
from app.simulator import lifecycle
from app.utils.clock import now_utc

log = logging.getLogger("twiggy.simulator")
state: dict[str, Any] = {"last_tick": None, "advanced": 0, "errors": 0}


async def tick(batch: int = 50, sessionmaker: Any = None) -> int:
    advanced = 0
    sm = sessionmaker or get_sessionmaker()
    async with sm() as db:
        q = (select(Order).where(Order.next_transition_at.is_not(None), Order.next_transition_at <= now_utc(),
                                 Order.status.not_in(list(lifecycle.TERMINAL)))
             .order_by(Order.next_transition_at).limit(batch))
        if db.get_bind().dialect.name == "postgresql":
            q = q.with_for_update(skip_locked=True)
        for o in (await db.execute(q)).scalars().all():
            nxt = lifecycle.next_status(o.status)
            if nxt is None or not lifecycle.is_legal(o.status, nxt):
                o.next_transition_at = None
                continue
            o.status = nxt
            o.next_transition_at = lifecycle.schedule(nxt, now_utc(), o.eta_details)
            db.add(OrderStatusEvent(order_id=o.id, status=nxt, message=lifecycle.MESSAGES[nxt]))
            advanced += 1
        await db.commit()
    state["last_tick"] = now_utc().isoformat()
    state["advanced"] += advanced
    return advanced


async def run_forever() -> None:
    poll = get_settings().simulator_poll_seconds
    log.info("order simulator started (mode=%s)", get_settings().order_simulation_mode)
    while True:
        try:
            await tick()
        except asyncio.CancelledError:
            raise
        except Exception:  # keep running; surface via /ready
            state["errors"] += 1
            log.exception("simulator tick failed")
        await asyncio.sleep(poll)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_forever())
