import hashlib
import math
import time

from app.config import settings


class FixedWindowLimiter:
    def __init__(self, cap: int, window_seconds: float, clock=time.monotonic):
        self.cap = cap
        self.window_seconds = window_seconds
        self.clock = clock
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str) -> bool:
        if self.cap <= 0:
            return True
        now = self.clock()
        hits = [t for t in self._hits.get(key, []) if t > now - self.window_seconds]
        self._hits[key] = hits
        if len(hits) >= self.cap:
            return False
        hits.append(now)
        return True

    def retry_after(self, key: str) -> int:
        if self.cap <= 0:
            return 0
        now = self.clock()
        hits = [t for t in self._hits.get(key, []) if t > now - self.window_seconds]
        if len(hits) < self.cap:
            return 0
        return max(1, math.ceil(hits[0] + self.window_seconds - now))


_limiter: FixedWindowLimiter | None = None


def get_rate_limiter() -> FixedWindowLimiter:
    global _limiter
    if _limiter is None:
        _limiter = FixedWindowLimiter(
            cap=settings.public_rate_limit_per_minute, window_seconds=60.0
        )
    return _limiter


def reset_rate_limiter() -> None:
    global _limiter
    _limiter = None


def rate_limit_key(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()
