"""Redis-backed & in-memory rate limiting and login brute-force protection (NFR-010)."""

import asyncio
import time
from abc import ABC, abstractmethod
from collections import defaultdict
from dataclasses import dataclass

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import Settings, get_settings


@dataclass(frozen=True, slots=True)
class RateLimitResult:
    """Outcome of a single rate-limit check."""

    allowed: bool
    limit: int
    remaining: int
    retry_after: int


class RateLimiter(ABC):
    """Abstract rate limiter and brute-force lockout store."""

    @abstractmethod
    async def check_rate_limit(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int = 60,
    ) -> RateLimitResult:
        """Consume 1 unit in the rate-limit window for `key`."""

    @abstractmethod
    async def get_lockout_remaining(self, key: str) -> int:
        """Return remaining lockout seconds for `key`, or 0 if not locked."""

    @abstractmethod
    async def record_failed_attempt(
        self,
        key: str,
        *,
        max_attempts: int,
        lockout_seconds: int,
    ) -> int:
        """Record a failed auth attempt; return lockout seconds if threshold reached."""

    @abstractmethod
    async def clear_failed_attempts(self, key: str) -> None:
        """Reset failed attempt counter after a successful login."""


class InMemoryRateLimiter(RateLimiter):
    """Process-local rate limiter for unit tests and dev without Redis."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._windows: dict[str, tuple[int, float]] = {}
        self._failures: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))
        self._lockouts: dict[str, float] = {}

    async def check_rate_limit(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int = 60,
    ) -> RateLimitResult:
        now = time.monotonic()
        async with self._lock:
            count, reset_at = self._windows.get(key, (0, 0.0))
            if now >= reset_at:
                count = 0
                reset_at = now + window_seconds
            count += 1
            self._windows[key] = (count, reset_at)
            remaining = max(0, limit - count)
            retry_after = max(1, int(reset_at - now)) if count > limit else 0
            return RateLimitResult(
                allowed=count <= limit,
                limit=limit,
                remaining=remaining,
                retry_after=retry_after,
            )

    async def get_lockout_remaining(self, key: str) -> int:
        now = time.monotonic()
        async with self._lock:
            until = self._lockouts.get(key, 0.0)
            if until > now:
                return max(1, int(until - now))
            self._lockouts.pop(key, None)
            return 0

    async def record_failed_attempt(
        self,
        key: str,
        *,
        max_attempts: int,
        lockout_seconds: int,
    ) -> int:
        now = time.monotonic()
        async with self._lock:
            count, window_end = self._failures.get(key, (0, 0.0))
            if now >= window_end:
                count = 0
            count += 1
            self._failures[key] = (count, now + lockout_seconds)
            if count >= max_attempts:
                self._lockouts[key] = now + lockout_seconds
                return lockout_seconds
            return 0

    async def clear_failed_attempts(self, key: str) -> None:
        async with self._lock:
            self._failures.pop(key, None)
            self._lockouts.pop(key, None)


class RedisRateLimiter(RateLimiter):
    """Redis-backed distributed rate limiter and brute-force tracker."""

    def __init__(self, redis_url: str) -> None:
        import redis.asyncio as aioredis

        self._redis = aioredis.from_url(redis_url, decode_responses=True)

    async def check_rate_limit(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: int = 60,
    ) -> RateLimitResult:
        rkey = f"rl:{key}"
        count = int(await self._redis.incr(rkey))
        if count == 1:
            await self._redis.expire(rkey, window_seconds)
        ttl = int(await self._redis.ttl(rkey))
        ttl = max(1, ttl) if ttl > 0 else window_seconds
        return RateLimitResult(
            allowed=count <= limit,
            limit=limit,
            remaining=max(0, limit - count),
            retry_after=ttl if count > limit else 0,
        )

    async def get_lockout_remaining(self, key: str) -> int:
        ttl = int(await self._redis.ttl(f"lockout:{key}"))
        return ttl if ttl > 0 else 0

    async def record_failed_attempt(
        self,
        key: str,
        *,
        max_attempts: int,
        lockout_seconds: int,
    ) -> int:
        fkey = f"fails:{key}"
        count = int(await self._redis.incr(fkey))
        if count == 1:
            await self._redis.expire(fkey, lockout_seconds)
        if count >= max_attempts:
            await self._redis.set(f"lockout:{key}", "1", ex=lockout_seconds)
            return lockout_seconds
        return 0

    async def clear_failed_attempts(self, key: str) -> None:
        await self._redis.delete(f"fails:{key}", f"lockout:{key}")


def build_rate_limiter(settings: Settings | None = None) -> RateLimiter:
    """Instantiate configured rate limiter backend."""
    cfg = settings or get_settings()
    if cfg.RATE_LIMIT_BACKEND == "redis":
        return RedisRateLimiter(cfg.REDIS_URL)
    return InMemoryRateLimiter()


def get_client_ip(request: Request) -> str:
    """Extract client IP respecting X-Forwarded-For when behind reverse proxy."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Apply route-specific rate limits to sensitive auth, safety, and report endpoints."""

    def __init__(self, app, *, limiter: RateLimiter, settings: Settings | None = None) -> None:
        super().__init__(app)
        self._limiter = limiter
        self._settings = settings or get_settings()

    def _resolve_policy(self, path: str, method: str) -> tuple[str, int] | None:
        prefix = self._settings.API_V1_PREFIX
        if path.startswith(f"{prefix}/auth/") and method == "POST":
            return f"auth:{path}", self._settings.AUTH_RATE_LIMIT_PER_MINUTE
        if path.startswith(f"{prefix}/verification/") or path.startswith(f"{prefix}/verifier/"):
            return f"verification:{path}", self._settings.VERIFICATION_RATE_LIMIT_PER_MINUTE
        if path in (f"{prefix}/safety/sos", f"{prefix}/safety/duress") and method == "POST":
            return f"safety:{path}", self._settings.SAFETY_RATE_LIMIT_PER_MINUTE
        if path == f"{prefix}/reports" and method == "POST":
            return f"reports:{path}", self._settings.REPORTS_RATE_LIMIT_PER_MINUTE
        if path == f"{prefix}/rag/chat" and method == "POST":
            return f"rag:{path}", self._settings.RAG_RATE_LIMIT_PER_MINUTE
        return None

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        policy = self._resolve_policy(request.url.path, request.method)
        if policy is None:
            return await call_next(request)

        scope, limit = policy
        client_ip = get_client_ip(request)
        res = await self._limiter.check_rate_limit(
            f"{scope}:{client_ip}",
            limit=limit,
            window_seconds=60,
        )
        if not res.allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "rate_limit_exceeded",
                        "message": "Too many requests. Please slow down and try again later.",
                        "details": {"retry_after_seconds": res.retry_after},
                    }
                },
                headers={
                    "Retry-After": str(res.retry_after),
                    "X-RateLimit-Limit": str(res.limit),
                    "X-RateLimit-Remaining": "0",
                },
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(res.limit)
        response.headers["X-RateLimit-Remaining"] = str(res.remaining)
        return response
