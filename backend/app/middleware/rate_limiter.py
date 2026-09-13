"""
Rate Limiter Middleware for GeoShield API
Limits request frequency per IP to prevent abuse.

NOTE: This is an in-memory rate limiter suitable for single-worker development.
For production with multiple uvicorn workers, replace with Redis-backed rate
limiting (e.g., slowapi or custom Redis middleware) to share state across workers.
"""
import time
import logging
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from app.config import settings

logger = logging.getLogger("northstar.ratelimiter")

# Maximum number of tracked IPs before LRU eviction (Fix 1.5 - memory leak)
MAX_TRACKED_IPS = 10000
# Prune empty keys every N requests to prevent unbounded growth
PRUNE_INTERVAL = 1000


class RateLimiter(BaseHTTPMiddleware):
    """
    Simple in-memory rate limiter.
    Limits: 100 requests/minute for general API, 10 requests/minute for auth.

    NOTE: This is in-memory, so with multiple uvicorn workers each process has
    its own counters (the effective limit is multiplied by the worker count).
    Set REDIS_URL to enable a shared, cross-worker limiter.
    """

    def __init__(self, app, general_limit: int = None, auth_limit: int = None, window_seconds: int = None):
        super().__init__(app)
        self.general_limit = general_limit if general_limit is not None else settings.rate_limit_general
        self.auth_limit = auth_limit if auth_limit is not None else settings.rate_limit_auth
        self.window_seconds = window_seconds if window_seconds is not None else settings.rate_limit_window
        # Regular dict — maintains insertion order in Python 3.7+ for LRU eviction
        self.requests: dict[str, list[float]] = {}
        self._request_count = 0

    def _get_client_ip(self, request: Request) -> str:
        """Resolve the client IP, only trusting X-Forwarded-For from known proxies.

        Trusting the header unconditionally lets any client spoof an arbitrary
        IP and bypass rate limiting entirely.
        """
        client_host = request.client.host if request.client else "unknown"
        if settings.trusted_proxies and client_host in settings.trusted_proxies:
            forwarded = request.headers.get("X-Forwarded-For")
            if forwarded:
                # Left-most entry is the original client.
                return forwarded.split(",")[0].strip()
        return client_host

    def _is_rate_limited(self, client_ip: str, path: str) -> bool:
        now = time.time()
        cutoff = now - self.window_seconds

        # Use stricter limit for auth endpoints
        limit = self.auth_limit if "/auth/" in path else self.general_limit
        key = f"{client_ip}:{'auth' if '/auth/' in path else 'general'}"

        # Get or create the list for this key
        entry = self.requests.get(key, [])
        # Clean old entries for this key
        entry = [t for t in entry if t > cutoff]

        if len(entry) >= limit:
            self.requests[key] = entry
            return True

        entry.append(now)

        # LRU tracking: move this key to the end (most recently used)
        # by deleting and re-inserting (dicts maintain insertion order in 3.7+)
        if key in self.requests:
            del self.requests[key]
        self.requests[key] = entry

        return False

    def _prune_empty_keys(self):
        """Remove keys with no recent entries to prevent unbounded memory growth."""
        now = time.time()
        cutoff = now - self.window_seconds
        empty_keys = [k for k, v in self.requests.items() if all(t <= cutoff for t in v)]
        for k in empty_keys:
            del self.requests[k]

    def _evict_oldest(self):
        """Evict oldest entries when MAX_TRACKED_IPS is exceeded (LRU)."""
        while len(self.requests) > MAX_TRACKED_IPS:
            # Pop the first (least recently used) item
            # next(iter(dict)) returns the first key in insertion order
            first_key = next(iter(self.requests))
            del self.requests[first_key]

    async def dispatch(self, request: Request, call_next):
        client_ip = self._get_client_ip(request)

        # Only skip health checks and static assets — NOT all non-API paths (Fix 2.6)
        # WebSocket paths (/ws/*) are now also rate-limited
        skip_paths = {"/health", "/api/health"}
        if request.url.path in skip_paths or request.url.path.startswith("/assets"):
            return await call_next(request)

        if self._is_rate_limited(client_ip, request.url.path):
            return Response(
                content='{"detail":"Rate limit exceeded. Try again later."}',
                status_code=429,
                media_type="application/json",
                headers={"Retry-After": str(self.window_seconds)},
            )

        # Periodic pruning to prevent memory leak (Fix 1.5)
        self._request_count += 1
        if self._request_count >= PRUNE_INTERVAL:
            self._request_count = 0
            self._prune_empty_keys()
            self._evict_oldest()

        return await call_next(request)


class RedisRateLimiter(RateLimiter):
    """Redis-backed limiter that shares counters across every uvicorn worker.

    The in-memory limiter multiplies the effective limit by the worker count
    (each process keeps its own counters), which makes it unreliable behind a
    multi-worker / multi-replica deployment. When ``REDIS_URL`` is configured we
    use an atomic fixed-window counter in Redis instead.

    Redis is an *optional* dependency: if the driver is missing or the server is
    unreachable we transparently fall back to the in-memory limiter rather than
    failing open (which would disable rate limiting entirely).
    """

    def __init__(self, app, general_limit: int = None, auth_limit: int = None,
                 window_seconds: int = None, redis_url: str = None):
        super().__init__(app, general_limit, auth_limit, window_seconds)
        self.redis_url = redis_url or settings.redis_url
        self._redis = None
        self._redis_failed = False

    async def _get_redis(self):
        if self._redis is not None or self._redis_failed:
            return self._redis
        try:
            import redis.asyncio as aioredis  # local import: optional dependency
            client = aioredis.from_url(self.redis_url, decode_responses=True)
            await client.ping()
            self._redis = client
            logger.info("Rate limiter using Redis at %s", self.redis_url)
        except Exception as exc:  # pragma: no cover - depends on environment
            self._redis_failed = True
            logger.warning(
                "Redis rate limiter unavailable (%s); falling back to in-memory limiter",
                exc,
            )
        return self._redis

    async def _redis_is_limited(self, client_ip: str, path: str) -> bool:
        limit = self.auth_limit if "/auth/" in path else self.general_limit
        scope = "auth" if "/auth/" in path else "general"
        window_id = int(time.time() // self.window_seconds)
        key = f"northstar:rl:{scope}:{client_ip}:{window_id}"
        # INCR is atomic, so concurrent workers cannot race past the limit.
        # EXPIRE is set in the same pipeline to keep keys self-cleaning.
        pipe = self._redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, self.window_seconds + 1)
        count, _ = await pipe.execute()
        return int(count) > limit

    async def dispatch(self, request: Request, call_next):
        client_ip = self._get_client_ip(request)

        skip_paths = {"/health", "/api/health"}
        if request.url.path in skip_paths or request.url.path.startswith("/assets"):
            return await call_next(request)

        redis_client = await self._get_redis()
        limited = False
        if redis_client is not None:
            try:
                limited = await self._redis_is_limited(client_ip, request.url.path)
            except Exception as exc:
                # A Redis blip must not disable rate limiting — degrade to memory.
                logger.warning("Redis rate check failed (%s); using in-memory fallback", exc)
                limited = self._is_rate_limited(client_ip, request.url.path)
        else:
            limited = self._is_rate_limited(client_ip, request.url.path)

        if limited:
            return Response(
                content='{"detail":"Rate limit exceeded. Try again later."}',
                status_code=429,
                media_type="application/json",
                headers={"Retry-After": str(self.window_seconds)},
            )

        self._request_count += 1
        if self._request_count >= PRUNE_INTERVAL:
            self._request_count = 0
            self._prune_empty_keys()
            self._evict_oldest()

        return await call_next(request)


def create_rate_limiter(app, **kwargs):
    """Pick the limiter implementation based on configuration.

    Uses Redis when ``REDIS_URL`` is set (correct across multiple workers),
    otherwise the in-memory limiter (fine for a single worker / local dev).
    """
    if settings.redis_url:
        return RedisRateLimiter(app, **kwargs)
    return RateLimiter(app, **kwargs)
