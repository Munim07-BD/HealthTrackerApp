"""A small in-memory rate limiter (per key, sliding window).

Good enough for one API process. If the API later runs as several processes
or servers, move the counters to a shared store such as Redis.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from threading import Lock

from fastapi import Request

from app.core.config import settings
from app.core.exceptions import AppError


class TooManyRequestsError(AppError):
    status_code = 429


class RateLimiter:
    def __init__(self, max_calls: int, per_seconds: float, clock: Callable[[], float] = time.monotonic):
        self.max_calls = max_calls
        self.per_seconds = per_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()

    def _recent(self, key: str, now: float) -> deque[float]:
        cutoff = now - self.per_seconds
        if len(self._hits) > 10_000:
            for stale in [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]:
                del self._hits[stale]
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= cutoff:
            hits.popleft()
        return hits

    def blocked(self, key: str) -> bool:
        """True when ``key`` has used up its calls, without counting this check."""
        if not settings.rate_limits_enabled:
            return False
        with self._lock:
            return len(self._recent(key, self._clock())) >= self.max_calls

    def hit(self, key: str) -> None:
        with self._lock:
            now = self._clock()
            self._recent(key, now).append(now)

    def allow(self, key: str) -> bool:
        """Count one call for ``key``; False when it is over the limit."""
        if not settings.rate_limits_enabled:
            return True
        with self._lock:
            now = self._clock()
            hits = self._recent(key, now)
            if len(hits) >= self.max_calls:
                return False
            hits.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_address(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# Failed logins and failed password checks, per role, account and address.
failed_logins = RateLimiter(
    max_calls=settings.max_failed_logins,
    per_seconds=settings.failed_login_window_minutes * 60,
)
# Reading values from a report (OCR is slow and CPU-heavy), per patient.
report_reading = RateLimiter(max_calls=20, per_seconds=60)
# Deleting an account, per patient.
account_deletion = RateLimiter(max_calls=5, per_seconds=3600)

TOO_MANY_LOGINS = "Too many failed attempts. Please wait a few minutes and try again."


def guarded_login[T](request: Request, role: str, identifier: str, attempt: Callable[[], T]) -> T:
    """Run a login (or password check); refuse once too many attempts have failed.

    Only failures count, so a person who signs in correctly is never slowed down.
    """
    key = f"{role}|{client_address(request)}|{identifier.strip().casefold()}"
    if failed_logins.blocked(key):
        raise TooManyRequestsError(TOO_MANY_LOGINS)
    try:
        return attempt()
    except AppError as error:
        if error.status_code in (400, 401):
            failed_logins.hit(key)
        raise


def limit(limiter: RateLimiter, key: str, message: str = "Too many requests. Please wait a minute and try again.") -> None:
    if not limiter.allow(key):
        raise TooManyRequestsError(message)
