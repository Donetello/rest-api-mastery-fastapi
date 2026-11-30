"""The one Redis client of the application, and what to do when Redis does not answer."""

import logging
from contextvars import ContextVar

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

from app.core.logging import request_id_var

logger = logging.getLogger("app.redis")

REDIS_FAILURES = (RedisError, OSError)  # a refused connection, a timeout, a reply Redis refused
SOCKET_TIMEOUT_SECONDS = 0.5  # a dead Redis must fail fast: a request should not wait for it

# The request in which Redis last failed, in this context.
failed_request: ContextVar[str | None] = ContextVar("failed_request", default=None)


def make_redis(url: str) -> Redis:
    """One client for the whole application. The library retries by default; this one does not."""
    return Redis.from_url(
        url,
        decode_responses=True,
        socket_timeout=SOCKET_TIMEOUT_SECONDS,
        socket_connect_timeout=SOCKET_TIMEOUT_SECONDS,
        retry=Retry(NoBackoff(), 0),
    )


def failed_in_this_request() -> bool:
    """Has Redis already failed in this request? Then do not wait for it a second time."""
    request_id = request_id_var.get()
    return request_id is not None and failed_request.get() == request_id


def mark_failed() -> None:
    failed_request.set(request_id_var.get())


def log_failure(what: str, error: Exception) -> None:
    """Say that Redis failed, once per request however many of its commands fail."""
    if failed_in_this_request():
        return
    mark_failed()
    logger.warning("Redis failed during %s: %s", what, error.__class__.__name__)
