"""The Render Blueprint case: the cache is off and there is no Redis. The real lifespan runs."""

import logging

import httpx
import pytest
from fastapi import FastAPI

from app.api.v1.deps import get_cache, get_redis
from app.config import get_settings
from app.core.rate_limit import InMemoryStore
from app.models.user import User
from tests.factories import make_task

TASKS = "/api/v1/tasks"


async def test_reads_writes_and_liveness_work_with_the_cache_off_and_no_redis(
    auth_client: httpx.AsyncClient,
    app_under_test: FastAPI,
    session,
    user: User,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    settings = get_settings()
    monkeypatch.setattr(settings, "cache_enabled", False)
    monkeypatch.setattr(settings, "redis_url", "redis://127.0.0.1:1/0")  # nothing listens there
    # The real cache and Redis client, from the lifespan below, not the test's fakes:
    app_under_test.dependency_overrides.pop(get_cache, None)
    app_under_test.dependency_overrides.pop(get_redis, None)
    await make_task(session, user, title="Already there")
    caplog.set_level(logging.WARNING)

    async with app_under_test.router.lifespan_context(app_under_test):
        assert isinstance(
            app_under_test.state.rate_limit_store, InMemoryStore
        )  # chosen, with a warning

        first = await auth_client.get(TASKS)
        second = await auth_client.get(TASKS)
        created = await auth_client.post(TASKS, json={"title": "Written without Redis"})
        item = await auth_client.get(f"{TASKS}/{created.json()['id']}")
        liveness = await auth_client.get("/api/v1/health")
        readiness = await auth_client.get("/api/v1/health/ready")

    assert [r.status_code for r in (first, second, created, item, liveness)] == [
        200,
        200,
        201,
        200,
        200,
    ]
    assert (first.headers["x-cache"], second.headers["x-cache"]) == ("miss", "miss")
    assert first.json()["items"][0]["title"] == "Already there"
    assert liveness.json() == {"status": "ok"}
    assert (
        readiness.status_code == 503 and "redis" in readiness.json()["detail"]
    )  # honest, and unused
    assert "counted in memory" in caplog.text  # the start-up choice was logged
    assert (
        "Redis failed during" not in caplog.text
    )  # and no request waited for or logged a Redis error
