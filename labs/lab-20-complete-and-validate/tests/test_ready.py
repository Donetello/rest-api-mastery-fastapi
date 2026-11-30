"""GET /health/ready asks the database and Redis; GET /health asks nobody."""

import httpx
import pytest
from fastapi import FastAPI

from app.db.session import get_session
from tests.fakes import FakeRedis


async def test_ready_is_ok_when_both_answer(client: httpx.AsyncClient):
    response = await client.get("/api/v1/health/ready")

    assert response.status_code == 200 and response.json() == {"status": "ok"}


async def test_ready_is_503_and_names_redis_when_redis_is_down(
    client: httpx.AsyncClient, fake_redis: FakeRedis
):
    fake_redis.up = False

    response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    detail = response.json()["detail"]
    assert "redis" in detail and "database" not in detail


class BrokenSession:
    async def execute(self, statement: object) -> None:
        raise ConnectionRefusedError("the database is down")

    async def rollback(self) -> None:
        pass


async def test_ready_is_503_and_names_the_database_when_it_is_down(
    client: httpx.AsyncClient, app_under_test: FastAPI
):
    async def broken_session():
        yield BrokenSession()

    app_under_test.dependency_overrides[get_session] = broken_session

    response = await client.get("/api/v1/health/ready")

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert "database" in detail and "redis" not in detail


async def test_ready_names_both_when_both_are_down(
    client: httpx.AsyncClient, app_under_test: FastAPI, fake_redis: FakeRedis
):
    async def broken_session():
        yield BrokenSession()

    app_under_test.dependency_overrides[get_session] = broken_session
    fake_redis.up = False

    response = await client.get("/api/v1/health/ready")

    assert "database and redis" in response.json()["detail"]


@pytest.mark.parametrize("redis_up", [True, False])
async def test_health_never_asks_a_dependency(
    client: httpx.AsyncClient, fake_redis: FakeRedis, redis_up
):
    fake_redis.up = redis_up

    response = await client.get("/api/v1/health")

    assert response.status_code == 200 and response.json() == {"status": "ok"}
