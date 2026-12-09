"""In-memory TTL cache for expensive (mostly Yahoo) reads, with ``cached_age`` support."""
import threading
import time
from collections.abc import Callable
from typing import Any

# TTLs in seconds.
TTL_LEAGUES = 600
TTL_ROSTER = 60
TTL_MATCHUP = 300
TTL_STANDINGS = 300
TTL_WAIVERS = 120
TTL_TRANSACTIONS = 60
TTL_ALL_ROSTERS = 120
TTL_IL = 120
TTL_DTD = 120
TTL_EMPTY_SLOTS = 300
TTL_TOP_AVAIL = 300
TTL_TOP_STATS = 600
TTL_UPGRADES = 600
TTL_ADP = 600
TTL_MATCHUP_SCORES = 300


class TTLCache:
    def __init__(self):
        self._store: dict[str, tuple[Any, float]] = {}
        self._lock = threading.Lock()

    def get(self, key: str, ttl: float) -> Any | None:
        """Cached value if younger than ``ttl`` seconds, else None."""
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            if time.time() - entry[1] > ttl:
                del self._store[key]
                return None
            return entry[0]

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._store[key] = (value, time.time())

    def age(self, key: str) -> float | None:
        """Seconds since ``key`` was cached, or None."""
        with self._lock:
            entry = self._store.get(key)
            return None if entry is None else round(time.time() - entry[1], 1)

    def invalidate(self, *keys: str) -> None:
        with self._lock:
            for k in keys:
                self._store.pop(k, None)

    def invalidate_prefix(self, prefix: str) -> None:
        with self._lock:
            for k in [k for k in self._store if k.startswith(prefix)]:
                del self._store[k]

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def fetch(self, key: str, ttl: float, compute: Callable[[], Any], refresh: bool = False) -> tuple[Any, float]:
        """``(value, cached_age)``: the cached value, or ``compute()`` stored under ``key``."""
        value = None if refresh else self.get(key, ttl)
        if value is None:
            value = compute()
            self.set(key, value)
        return value, self.age(key)


cache = TTLCache()
