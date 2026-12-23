"""Límite de peticiones en memoria, por clave y ventana deslizante (un solo proceso)."""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from app.errors import ApiError

MAX_KEYS = 10_000


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        hits = self._hits.get(key)
        if hits is None:
            return deque()
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if not hits:
            del self._hits[key]
        return hits

    def retry_after(self, key: str) -> int:
        """Segundos hasta poder volver a intentarlo; 0 si no está bloqueada."""
        with self._lock:
            now = self._clock()
            hits = self._recent(key, now)
            if len(hits) < self.limit:
                return 0
            return max(1, math.ceil(hits[0] + self.window - now))

    def record(self, key: str) -> None:
        with self._lock:
            now = self._clock()
            if len(self._hits) >= MAX_KEYS:
                for candidate in list(self._hits):
                    self._recent(candidate, now)
            self._hits.setdefault(key, deque()).append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


def too_many_requests(retry_after: int) -> ApiError:
    return ApiError(
        429,
        "RATE_LIMITED",
        "Demasiados intentos. Inténtalo de nuevo más tarde.",
        headers={"Retry-After": str(retry_after)},
    )
