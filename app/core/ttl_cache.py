"""Cache em memória com TTL — reduz idas ao banco na nuvem (Oregon ↔ Brasil)."""

from __future__ import annotations

import time
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class TtlCache:
    """Cache processo-local. Invalidate em escritas via clear()."""

    def __init__(self, ttl_seconds: float = 300.0):
        self.ttl_seconds = float(ttl_seconds)
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        item = self._store.get(key)
        if item is None:
            return None
        ts, value = item
        if (time.monotonic() - ts) > self.ttl_seconds:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: T) -> T:
        self._store[key] = (time.monotonic(), value)
        return value

    def clear(self) -> None:
        self._store.clear()

    def get_or_set(self, key: str, factory: Callable[[], T]) -> T:
        cached = self.get(key)
        if cached is not None:
            return cached
        return self.set(key, factory())
