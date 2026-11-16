"""Limitation de débit en mémoire (fenêtre glissante) par clé arbitraire.

Suffisant pour une instance unique ; derrière plusieurs réplicas, remplacer le
stockage par Redis en conservant la même interface.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def rate_limit(name: str, limit: int, window_seconds: int):
    """Dépendance FastAPI : `Depends(rate_limit("login", 10, 300))`."""

    def dependency(request: Request) -> None:
        client = request.client.host if request.client else "unknown"
        if not limiter.check(f"{name}:{client}", limit, window_seconds):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Trop de requêtes. Réessayez dans quelques instants.",
            )

    return dependency
