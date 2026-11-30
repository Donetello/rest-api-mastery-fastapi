"""RedisStore against a real Redis (database 15), and the choice of store at start-up."""

import asyncio
import logging
import time

import pytest
from redis.asyncio import Redis

from app.core.logging import request_id_var
from app.core.rate_limit import InMemoryStore, RedisStore, StoreUnavailable, choose_store


async def test_hits_are_counted_per_key(redis_client: Redis):
    store = RedisStore(redis_client)

    assert [await store.hit("a", 60) for _ in range(3)] == [1, 2, 3]
    assert await store.hit("b", 60) == 1  # another key has its own window


async def test_the_first_hit_sets_the_expiry_and_later_hits_do_not_move_it(redis_client: Redis):
    store = RedisStore(redis_client)

    await store.hit("a", 60)
    first = await redis_client.pttl("ratelimit:a")
    await asyncio.sleep(0.05)
    await store.hit("a", 60)

    assert 0 < await redis_client.pttl("ratelimit:a") < first  # a fixed window, not a sliding one
    assert 0 < await store.ttl("a") <= 60


async def test_the_window_ends_and_counting_starts_again(redis_client: Redis):
    store = RedisStore(redis_client)
    await store.hit("a", 1)
    await store.hit("a", 1)

    await asyncio.sleep(1.1)

    assert await store.hit("a", 1) == 1
    assert await store.ttl("never-seen") == 0


async def test_a_counter_that_somehow_has_no_expiry_gets_one(redis_client: Redis):
    await redis_client.set("ratelimit:stuck", 40)  # what a crashed INCR-then-EXPIRE would leave
    store = RedisStore(redis_client)

    assert await store.hit("stuck", 60) == 41
    assert 0 < await redis_client.ttl("ratelimit:stuck") <= 60


async def test_concurrent_hits_are_all_counted(redis_client: Redis):
    store = RedisStore(redis_client)

    counts = await asyncio.gather(*(store.hit("busy", 60) for _ in range(50)))

    assert sorted(counts) == list(range(1, 51))  # no hit lost, none counted twice


async def test_an_unreachable_redis_raises_store_unavailable(dead_redis: Redis):
    store = RedisStore(dead_redis)

    with pytest.raises(StoreUnavailable):
        await store.hit("a", 60)
    with pytest.raises(StoreUnavailable):
        await store.ttl("a")


async def test_after_one_failure_the_same_request_does_not_wait_again(dead_redis: Redis):
    store = RedisStore(dead_redis)
    request_id_var.set("request-a")

    with pytest.raises(StoreUnavailable):
        await store.hit("a", 60)
    started = time.perf_counter()
    with pytest.raises(StoreUnavailable):
        await store.hit("a", 60)
    with pytest.raises(StoreUnavailable):
        await store.ttl("a")

    assert time.perf_counter() - started < 0.05  # answered at once, without touching Redis
    request_id_var.set(None)


async def test_start_up_picks_redis_when_it_answers(redis_client: Redis):
    assert isinstance(await choose_store(redis_client), RedisStore)


async def test_start_up_falls_back_to_memory_with_a_warning(
    dead_redis: Redis, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.WARNING, logger="app.rate_limit")

    store = await choose_store(dead_redis)

    assert isinstance(store, InMemoryStore)
    assert "counted in memory" in caplog.text
