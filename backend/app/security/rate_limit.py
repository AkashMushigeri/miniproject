"""Lightweight in-memory sliding-window rate limiter for API endpoints."""

from collections import defaultdict, deque
import threading
import time
from fastapi import HTTPException, Request, status

from backend.app.config import get_settings


class SlidingWindowRateLimiter:
    """Thread-safe sliding window rate limiter keyed by client IP and bucket."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, max_requests: int | None = None) -> None:
        limit = max_requests if max_requests is not None else self.max_requests
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[key]
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many requests. Please wait briefly and try again.",
                )
            q.append(now)


_limiter = SlidingWindowRateLimiter()


def reset_rate_limiter() -> None:
    """Clear tracked rate-limit hits (used by isolated test fixtures)."""
    with _limiter._lock:
        _limiter._hits.clear()


def rate_limit_dependency(bucket: str = "default", max_per_minute: int | None = None):
    """Return a FastAPI dependency enforcing per-IP rate limits."""

    def _limit(request: Request) -> None:
        settings = get_settings()
        limit = max_per_minute or settings.RATE_LIMIT_PER_MINUTE
        client_host = request.client.host if request.client else "unknown"
        _limiter.check(f"{bucket}:{client_host}", max_requests=limit)

    return _limit
