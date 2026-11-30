"""A per-user cache of task responses in Redis. It never raises: Redis down means no cache."""

import hashlib
from urllib.parse import parse_qsl, urlencode

from redis.asyncio import Redis

from app.core.redis_client import REDIS_FAILURES, failed_in_this_request, log_failure


class TaskCache:
    """Keys look like tasks:<user id>:v<version>:<hash of the path and the query>.

    The version is a counter per user. A write bumps it, so every key the user had is simply never
    read again (and expires). The cached value is the response body, exactly as it was sent.
    """

    def __init__(self, redis: Redis, ttl_seconds: int, enabled: bool = True) -> None:
        self.redis = redis
        self.ttl_seconds = ttl_seconds
        self.enabled = enabled

    async def key_for(self, user_id: int, path: str, query: str) -> str | None:
        """The key of this user's response to this request; None when there is no cache to use."""
        if not self.enabled or failed_in_this_request():
            return None
        try:
            version = await self.redis.get(f"tasks:{user_id}:version") or "0"
        except REDIS_FAILURES as error:
            log_failure("reading the cache version", error)
            return None
        pairs = sorted(parse_qsl(query, keep_blank_values=True))  # ?b=2&a=1 is ?a=1&b=2
        digest = hashlib.sha256(f"{path}?{urlencode(pairs)}".encode()).hexdigest()[:16]
        return f"tasks:{user_id}:v{version}:{digest}"

    async def get(self, key: str | None) -> str | None:
        if key is None or failed_in_this_request():
            return None
        try:
            return await self.redis.get(key)
        except REDIS_FAILURES as error:
            log_failure("a cache read", error)
            return None

    async def set(self, key: str | None, value: str) -> None:
        if key is None or failed_in_this_request():
            return
        try:
            await self.redis.set(key, value, ex=self.ttl_seconds)
        except REDIS_FAILURES as error:
            log_failure("a cache write", error)

    async def invalidate_user(self, user_id: int) -> None:
        """Forget everything cached for this user: a new version number is a new set of keys."""
        if not self.enabled or failed_in_this_request():
            return
        try:
            await self.redis.incr(f"tasks:{user_id}:version")
        except REDIS_FAILURES as error:
            log_failure("a cache invalidation", error)
