"""A real Redis for the tests of the cache and of the Redis rate-limit store (compose: `redis`)."""

from collections.abc import AsyncIterator

import pytest
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.redis_client import make_redis
from tests.environment import TEST_REDIS_URL, require_test_redis


@pytest.fixture
async def redis_client() -> AsyncIterator[Redis]:
    """A client for Redis database 15, emptied before the test. Says so if Redis is missing."""
    require_test_redis(TEST_REDIS_URL)
    client = make_redis(TEST_REDIS_URL)
    try:
        await client.flushdb()
    except (RedisError, OSError) as error:
        await client.aclose()
        pytest.fail(
            f"Redis is not running at {TEST_REDIS_URL} ({error.__class__.__name__}). "
            "Start it with `docker compose up -d --wait redis` "
            "(set REDIS_PORT in .env if 6379 is taken).",
            pytrace=False,
        )
    yield client
    await client.flushdb()
    await client.aclose()


@pytest.fixture
def dead_redis() -> Redis:
    """A client whose server is not there: the real errors of a Redis that is down."""
    return make_redis("redis://127.0.0.1:1/0")  # nothing listens on port 1
