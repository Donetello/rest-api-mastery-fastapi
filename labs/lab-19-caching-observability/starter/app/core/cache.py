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
        raise NotImplementedError  # typed in the lesson

    async def get(self, key: str | None) -> str | None:
        raise NotImplementedError  # typed in the lesson

    async def set(self, key: str | None, value: str) -> None:
        raise NotImplementedError  # typed in the lesson

    async def invalidate_user(self, user_id: int) -> None:
        """Forget everything cached for this user: a new version number is a new set of keys."""
        raise NotImplementedError  # typed in the lesson
