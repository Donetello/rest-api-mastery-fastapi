"""Rate limiting: a fixed-window counter per key, in Redis (shared) or in memory (one process)."""

import logging
import math
import time
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal, Protocol

from fastapi import Depends, Request, Response
from redis.asyncio import Redis

from app.api.v1.deps import get_current_user  # the "user" key is the signed-in user's id
from app.core.errors import RateLimitedError, ServiceUnavailableError
from app.core.redis_client import REDIS_FAILURES, failed_in_this_request, mark_failed
from app.models.user import User

logger = logging.getLogger("app.rate_limit")

SWEEP_SECONDS = 30  # how often expired windows are thrown away
# Counting and setting the expiry are ONE command for Redis: if the process dies between the two
# steps of a client, a counter could be left that never expires and blocks its key for ever.
COUNT_AND_EXPIRE = """
local count = redis.call('INCR', KEYS[1])
if redis.call('TTL', KEYS[1]) < 0 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


class StoreUnavailable(Exception):
    """The store cannot be reached (Redis is down). The limiter decides what that means."""


class RateLimitStore(Protocol):
    """What the limiter needs from a store, so lab 19 can put Redis behind the same two methods."""

    async def hit(
        self, key: str, window_seconds: int
    ) -> int: ...  # count one request for this key; return how many the window has seen

    async def ttl(self, key: str) -> int: ...  # seconds until this key's window ends


class RedisStore:
    """The same two methods over Redis: every process, and every restart, shares the counters."""

    PREFIX = "ratelimit:"

    def __init__(self, redis: Redis) -> None:
        self.redis = redis
        # A Lua script: Redis runs it as one step, nothing can happen between its two commands.
        self.count_and_expire = redis.register_script(COUNT_AND_EXPIRE)

    async def hit(self, key: str, window_seconds: int) -> int:
        if failed_in_this_request():
            raise StoreUnavailable  # do not wait for a Redis that just did not answer
        try:
            return int(await self.count_and_expire(keys=[self.PREFIX + key], args=[window_seconds]))
        except REDIS_FAILURES as error:
            mark_failed()  # so the cache, later in this request, does not wait for it either
            raise StoreUnavailable from error

    async def ttl(self, key: str) -> int:
        if failed_in_this_request():
            raise StoreUnavailable
        try:
            milliseconds = await self.redis.pttl(self.PREFIX + key)  # -2: no key, -1: no expiry
        except REDIS_FAILURES as error:
            raise StoreUnavailable from error
        return max(0, math.ceil(milliseconds / 1000))


class InMemoryStore:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock  # a monotonic clock: it never jumps back when the system time changes
        self.windows: dict[str, tuple[float, int]] = {}  # key -> (when its window ends, hits)
        self.next_sweep = clock() + SWEEP_SECONDS

    async def hit(self, key: str, window_seconds: int) -> int:
        now = self.clock()
        self.drop_expired(now)
        ends_at, count = self.windows.get(key, (0.0, 0))
        if ends_at <= now:  # no window yet, or the last one ended: this hit opens a new one
            ends_at, count = now + window_seconds, 0
        self.windows[key] = (ends_at, count + 1)
        return count + 1

    async def ttl(self, key: str) -> int:
        ends_at, _ = self.windows.get(key, (0.0, 0))
        return max(0, math.ceil(ends_at - self.clock()))

    def drop_expired(self, now: float) -> None:
        """Without this the dictionary would keep one entry for every client ever seen."""
        if now < self.next_sweep:
            return
        self.windows = {key: window for key, window in self.windows.items() if window[0] > now}
        self.next_sweep = now + SWEEP_SECONDS


async def choose_store(redis: Redis) -> RateLimitStore:
    """Redis when it answers at start-up; otherwise this process's memory, and a warning."""
    try:
        await redis.ping()
    except REDIS_FAILURES as error:
        logger.warning(
            "Redis is not reachable (%s): rate limits are counted in memory, per process",
            error.__class__.__name__,
        )
        return InMemoryStore()
    return RedisStore(redis)


def get_store(request: Request) -> RateLimitStore:
    return request.app.state.rate_limit_store  # memory from create_app, then the lifespan chooses


StoreDep = Annotated[RateLimitStore, Depends(get_store)]


async def count_request(
    store: RateLimitStore,
    response: Response,
    name: str,
    who: str,
    limit: int,
    window_seconds: int,
    store_down: Literal["open", "closed"],
) -> None:
    key = f"{name}:{who}"
    try:
        count = await store.hit(key, window_seconds)
    except StoreUnavailable:
        if store_down == "closed":  # no counter, so nobody may try: for guessable secrets
            raise ServiceUnavailableError(
                "Rate limiting is unavailable. Try again shortly."
            ) from None
        logger.warning("The %s limit is not applied: its store is unavailable", name)
        return  # open: the limit protects capacity, and an outage must not become a second one
    headers = {
        "X-RateLimit-Limit": str(limit),
        "X-RateLimit-Remaining": str(max(limit - count, 0)),
    }
    if count > limit:
        try:
            retry_after = max(1, await store.ttl(key))
        except StoreUnavailable:
            retry_after = window_seconds  # the longest a client could have to wait
        raise RateLimitedError("Too many requests. Try again later.", retry_after, headers)
    response.headers.update(headers)


def rate_limit(
    name: str,
    limit: int,
    window_seconds: int,
    key: Literal["ip", "user"],
    store_down: Literal["open", "closed"] = "open",
) -> Callable[..., Awaitable[None]]:
    """A dependency: `limit` requests per `window_seconds` for each IP address or each user.

    `store_down` is what happens when the counters cannot be reached: let the request through
    ("open"), or refuse it with a 503 ("closed").
    """

    async def limit_by_ip(request: Request, response: Response, store: StoreDep) -> None:
        # The connection's address: with --no-proxy-headers no header can change it.
        address = request.client.host if request.client else "unknown"
        await count_request(store, response, name, address, limit, window_seconds, store_down)

    async def limit_by_user(
        user: Annotated[User, Depends(get_current_user)], response: Response, store: StoreDep
    ) -> None:
        await count_request(store, response, name, str(user.id), limit, window_seconds, store_down)

    return limit_by_user if key == "user" else limit_by_ip
