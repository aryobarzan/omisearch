"""Zero-dependency in-memory sliding-window rate limiter for FastAPI endpoints.

Designed around a minimal interface so multi-node deployments can swap the
in-memory store for Redis or reverse-proxy (Nginx `limit_req`) enforcement.
"""

from __future__ import annotations

import math
import time
from collections import deque
from os import getenv
from threading import Lock

from core.dependencies import get_current_user
from fastapi import Depends, HTTPException, Request, Response, status
from models.user import User

WINDOW_SECONDS = 60.0
DEFAULT_AUTH_LIMIT_PER_MIN = 10
DEFAULT_ANALYSIS_LIMIT_PER_MIN = 20


def _parse_limit(env_var: str, default: int) -> int:
    raw = getenv(env_var)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    return request.client.host if request.client else "unknown"


# NOTE: I opted for a sliding window, rather than a fixed window:
# - A fixed window would mean a user could potentially send in `DEFAULT_ANALYSIS_LIMIT_PER_MIN` (e.g. 20) requests
# at 12:14:59, followed by another 20 at 12:15:00.
# - On the other hand, a sliding window dynamically syncs with the latest/rolling `WINDOW_SECONDS` to determine
# the available limit.
class SlidingWindowRateLimiter:
    """Thread-safe per-key sliding-window counter."""

    def __init__(self, *, window_seconds: float = WINDOW_SECONDS) -> None:
        self._window = window_seconds
        self._buckets: dict[str, deque[float]] = {}
        self._lock = Lock()

    def check(self, key: str, limit: int) -> tuple[bool, int, int]:
        """Record a request if under `limit`.

        Returns `(allowed, remaining, retry_after_seconds)`.
        """
        if limit <= 0:
            return True, 0, 0
        # Ensures things like daylight-savings time don't suddenly cause jumps in the sliding window
        now = time.monotonic()
        # Example, if now is 12:15PM and the window is 60 seconds, a request falling between 12:14:00PM and 12:15:00PM
        # would fall within the sliding window quota.
        cutoff = now - self._window
        # Prevent race condition for concurrent FastAPI worker threads attempting to modify the same _buckets
        with self._lock:
            # create sliding window entry for the given key if it does not exist yet
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                # Timestamps are sorted chronologically (ascending), so left-most item resolves to the oldest timestamp
                bucket.popleft()
            # The client is rate-limited - they must wait `retry_after` seconds to try again
            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(bucket[0] + self._window - now))
                return False, 0, retry_after
            # Otherwise, not rate-limited, so we record the current timestamp as the latest element in the sliding window
            bucket.append(now)
            remaining = max(0, limit - len(bucket))
            return True, remaining, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


# In-memory limiter: in a larger, production-scale solution, this would be replaced by a bespoke framework, such as Redis.
# In-memory is acceptable for our prototype, given that we have a singular backend service node.
_limiter = SlidingWindowRateLimiter()


def reset_rate_limiters() -> None:
    """Clear all in-memory rate-limit buckets (used by pytest fixtures)."""
    _limiter.reset()


def _enforce_rate_limit(
    response: Response, *, scope: str, key: str, limit: int
) -> None:
    if limit <= 0:
        return
    allowed, remaining, retry_after = _limiter.check(f"{scope}:{key}", limit)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait before trying again.",
            headers={
                "Retry-After": str(retry_after),
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": "0",
            },
        )
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(remaining)


def rate_limit_auth(request: Request, response: Response) -> None:
    """Per-IP sliding-window limit for Argon2-heavy `/auth/*` endpoints."""
    limit = _parse_limit("RATE_LIMIT_AUTH_PER_MINUTE", DEFAULT_AUTH_LIMIT_PER_MIN)
    _enforce_rate_limit(response, scope="auth", key=_client_ip(request), limit=limit)


def rate_limit_analysis(
    response: Response,
    current_user: User = Depends(get_current_user),
) -> None:
    """Per-user sliding-window limit for CPU/IO-heavy `/analyses/*` mutation endpoints."""
    limit = _parse_limit(
        "RATE_LIMIT_ANALYSIS_PER_MINUTE", DEFAULT_ANALYSIS_LIMIT_PER_MIN
    )
    _enforce_rate_limit(
        response, scope="analysis", key=str(current_user.id), limit=limit
    )
