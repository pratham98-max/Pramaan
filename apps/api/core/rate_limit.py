"""Lightweight per-IP sliding-window rate limiter."""

from __future__ import annotations

import ipaddress
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """In-memory per-client-IP sliding-window request limiter."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1, window_seconds)
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> bool:
        """Record a request for `key` and return True if allowed, False if rate limited."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if len(self._hits) > 10_000:  # forget quiet clients, so memory cannot grow for ever
                for old in [k for k, hits in self._hits.items() if not hits or hits[-1] < cutoff]:
                    del self._hits[old]
            bucket = self._hits[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(now)
            return True

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets."""
        with self._lock:
            self._hits.clear()


def _client_key(host: str) -> str:
    """The client's address; for IPv6 its /64 network, because one user owns that many addresses.

    `X-Forwarded-For` is not read here: anyone can send it. uvicorn does read it for connections
    from this computer, unless started with `--no-proxy-headers`. Behind a proxy, use
    `--forwarded-allow-ips <proxy address>` instead, which sets the real client address.
    """
    try:
        if ipaddress.ip_address(host).version == 6:
            return str(ipaddress.ip_network(f"{host}/64", strict=False))
    except ValueError:
        pass
    return host


def enforce_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing app-state SlidingWindowRateLimiter."""
    limiter = getattr(request.app.state, "rate_limiter", None)
    if limiter is None:
        return
    if not limiter.check(_client_key(request.client.host if request.client else "unknown")):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again shortly.",
        )
