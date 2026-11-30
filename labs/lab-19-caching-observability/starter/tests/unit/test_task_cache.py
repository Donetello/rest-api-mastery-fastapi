"""TaskCache against a real Redis (database 15): the key, the version, the expiry, failures."""

import logging
import re

import pytest
from redis.asyncio import Redis

from app.core.cache import TaskCache
from app.core.logging import request_id_var

KEY_SHAPE = r"tasks:7:v0:[0-9a-f]{16}"


async def test_the_key_names_the_user_the_version_and_a_hash_of_path_and_query(redis_client: Redis):
    cache = TaskCache(redis_client, ttl_seconds=60)

    key = await cache.key_for(7, "/api/v1/tasks", "limit=5")

    assert key is not None
    assert re.fullmatch(KEY_SHAPE, key), key
    assert key != await cache.key_for(7, "/api/v1/tasks", "limit=6")
    assert key != await cache.key_for(7, "/api/v1/tasks/1", "limit=5")
    assert key != await cache.key_for(8, "/api/v1/tasks", "limit=5")  # the user is in the key


async def test_the_order_of_the_query_does_not_matter(redis_client: Redis):
    cache = TaskCache(redis_client, ttl_seconds=60)

    assert await cache.key_for(1, "/p", "b=2&a=1") == await cache.key_for(1, "/p", "a=1&b=2")


async def test_a_value_is_stored_with_an_expiry_and_read_back(redis_client: Redis):
    cache = TaskCache(redis_client, ttl_seconds=60)
    key = await cache.key_for(7, "/api/v1/tasks", "")

    assert await cache.get(key) is None
    await cache.set(key, '{"items": []}')

    assert await cache.get(key) == '{"items": []}'
    assert 0 < await redis_client.ttl(key) <= 60  # nothing stays for ever


async def test_invalidating_a_user_makes_their_old_entries_unreachable(redis_client: Redis):
    cache = TaskCache(redis_client, ttl_seconds=60)
    mine, theirs = await cache.key_for(7, "/p", ""), await cache.key_for(8, "/p", "")
    await cache.set(mine, "mine")
    await cache.set(theirs, "theirs")

    await cache.invalidate_user(7)

    new_key = await cache.key_for(7, "/p", "")
    assert new_key != mine and new_key.startswith("tasks:7:v1:")
    assert await cache.get(new_key) is None  # a new version starts empty
    assert await cache.key_for(8, "/p", "") == theirs and await cache.get(theirs) == "theirs"


async def test_a_disabled_cache_has_no_keys_and_stores_nothing(redis_client: Redis):
    cache = TaskCache(redis_client, ttl_seconds=60, enabled=False)

    assert await cache.key_for(7, "/p", "") is None
    await cache.set(None, "x")
    await cache.invalidate_user(7)

    assert await redis_client.dbsize() == 0


async def test_redis_down_means_no_cache_and_no_exception(dead_redis: Redis):
    cache = TaskCache(dead_redis, ttl_seconds=60)

    assert await cache.key_for(7, "/p", "") is None
    assert await cache.get("tasks:7:v0:abc") is None
    await cache.set("tasks:7:v0:abc", "value")
    await cache.invalidate_user(7)  # none of these raised


class RefusingRedis:
    """Counts the commands it is sent, and refuses every one the way a Redis that is down does."""

    def __init__(self) -> None:
        self.commands = 0

    async def _refuse(self, *args: object, **kwargs: object) -> None:
        self.commands += 1
        raise ConnectionError("down")

    get = set = incr = _refuse


async def test_after_one_failure_the_rest_of_the_request_does_not_wait_for_redis_again():
    refusing = RefusingRedis()
    cache = TaskCache(refusing, ttl_seconds=60)  # type: ignore[arg-type]
    request_id_var.set("request-a")

    await cache.key_for(7, "/p", "")
    await cache.get("tasks:7:v0:abc")
    await cache.set("tasks:7:v0:abc", "value")
    await cache.invalidate_user(7)
    assert refusing.commands == 1  # one wait of 0.5 s, not four

    request_id_var.set("request-b")
    await cache.key_for(7, "/p", "")
    assert refusing.commands == 2  # the next request tries again: Redis may be back
    request_id_var.set(None)


async def test_a_failing_request_logs_the_redis_error_once(
    dead_redis: Redis, caplog: pytest.LogCaptureFixture
):
    cache = TaskCache(dead_redis, ttl_seconds=60)
    caplog.set_level(logging.WARNING, logger="app.redis")
    request_id_var.set("one-request")

    await cache.key_for(7, "/p", "")
    await cache.get("tasks:7:v0:abc")
    await cache.set("tasks:7:v0:abc", "value")
    assert len(caplog.records) == 1  # three failed commands, one line

    request_id_var.set("the-next-request")
    await cache.invalidate_user(7)
    assert len(caplog.records) == 2  # a new request may log again
    request_id_var.set(None)
