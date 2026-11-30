"""When the counters cannot be reached: the API limiter fails open, the login limiter closed."""

import logging

import httpx
import pytest
from fastapi import FastAPI

from app.core.rate_limit import StoreUnavailable
from app.models.user import User
from tests.factories import PASSWORD


class UnreachableStore:
    async def hit(self, key: str, window_seconds: int) -> int:
        raise StoreUnavailable

    async def ttl(self, key: str) -> int:
        raise StoreUnavailable


class OverTheLimitStore:
    """Counts far past any limit, but cannot say when the window ends."""

    async def hit(self, key: str, window_seconds: int) -> int:
        return 10_000

    async def ttl(self, key: str) -> int:
        raise StoreUnavailable


async def test_the_api_limiter_fails_open_and_says_so(
    auth_client: httpx.AsyncClient, app_under_test: FastAPI, caplog: pytest.LogCaptureFixture
):
    app_under_test.state.rate_limit_store = UnreachableStore()
    caplog.set_level(logging.WARNING, logger="app.rate_limit")

    response = await auth_client.get("/api/v1/tasks")

    assert response.status_code == 200  # the outage is not turned into a second one
    assert "x-ratelimit-limit" not in response.headers  # no counter, so no numbers to promise
    assert "api limit is not applied" in caplog.text


async def test_the_login_limiter_fails_closed(
    client: httpx.AsyncClient, app_under_test: FastAPI, user: User
):
    app_under_test.state.rate_limit_store = UnreachableStore()

    response = await client.post(
        "/api/v1/auth/login", data={"username": user.email, "password": PASSWORD}
    )  # the right password: without a counter nobody may guess, so nobody gets in

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["status"] == 503


async def test_a_429_without_a_ttl_still_tells_the_client_when_to_retry(
    auth_client: httpx.AsyncClient, app_under_test: FastAPI
):
    app_under_test.state.rate_limit_store = OverTheLimitStore()

    response = await auth_client.get("/api/v1/tasks")

    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"  # the whole window: the longest it can be
