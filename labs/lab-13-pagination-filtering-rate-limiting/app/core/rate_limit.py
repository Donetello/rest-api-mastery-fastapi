"""Rate limiting: a fixed-window counter per key, kept in memory (one store per app)."""

import math
import time
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal, Protocol

from fastapi import Depends, Request, Response

from app.api.v1.deps import get_current_user  # the "user" key is the signed-in user's id
from app.core.errors import RateLimitedError
from app.models.user import User

SWEEP_SECONDS = 30  # how often expired windows are thrown away


class RateLimitStore(Protocol):
    """What the limiter needs from a store, so lab 19 can put Redis behind the same two methods."""

    async def hit(self, key: str, window_seconds: int) -> int:
        """Count one request for this key; return how many the current window has seen."""
        ...

    async def ttl(self, key: str) -> int:
        """Seconds until this key's current window ends."""
        ...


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


def get_store(request: Request) -> RateLimitStore:
    return request.app.state.rate_limit_store  # made once, in create_app


StoreDep = Annotated[RateLimitStore, Depends(get_store)]


async def count_request(
    store: RateLimitStore, response: Response, name: str, who: str, limit: int, window_seconds: int
) -> None:
    key = f"{name}:{who}"
    count = await store.hit(key, window_seconds)
    headers = {
        "X-RateLimit-Limit": str(limit),
        "X-RateLimit-Remaining": str(max(limit - count, 0)),
    }
    if count > limit:
        retry_after = max(1, await store.ttl(key))
        raise RateLimitedError("Too many requests. Try again later.", retry_after, headers)
    response.headers.update(headers)


def rate_limit(
    name: str, limit: int, window_seconds: int, key: Literal["ip", "user"]
) -> Callable[..., Awaitable[None]]:
    """A dependency: `limit` requests per `window_seconds` for each IP address or each user."""

    async def limit_by_ip(request: Request, response: Response, store: StoreDep) -> None:
        # The address of the connection. Never X-Forwarded-For: any client can write that header.
        address = request.client.host if request.client else "unknown"
        await count_request(store, response, name, address, limit, window_seconds)

    async def limit_by_user(
        user: Annotated[User, Depends(get_current_user)], response: Response, store: StoreDep
    ) -> None:
        await count_request(store, response, name, str(user.id), limit, window_seconds)

    return limit_by_user if key == "user" else limit_by_ip
