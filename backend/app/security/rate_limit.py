"""Small in-memory sliding-window rate limiter (per process). Use a shared store if scaling out."""
from __future__ import annotations

import time
from collections import defaultdict, deque

from app.errors import CommerceError


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0) -> None:
        self.limit = limit
        self.window = window_seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self.hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.limit:
            raise CommerceError("RATE_LIMITED", "Too many requests.", {"retry_after_seconds": int(self.window - (now - q[0])) + 1})
        q.append(now)
        if len(self.hits) > 10_000:
            self.hits.clear()
