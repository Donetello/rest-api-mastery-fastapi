"""The client of the notification service, against a mocked service (respx): no real network."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator

import httpx
import pytest
import respx

from app.services import notifications
from app.services.notifications import BACKOFF_SECONDS, TIMEOUT, NotificationClient

URL = "http://notify.test/notifications"
SECRET_TITLE = "the-title-that-must-not-be-logged"


@pytest.fixture
async def notification_client() -> AsyncIterator[NotificationClient]:
    async with httpx.AsyncClient(base_url="http://notify.test", timeout=TIMEOUT) as http:
        yield NotificationClient(http)


@pytest.fixture
def pauses(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Replaces the backoff sleep so a test does not wait; keeps the pauses it would have made."""
    waited: list[float] = []

    async def record(seconds: float) -> None:
        waited.append(seconds)

    monkeypatch.setattr(notifications.asyncio, "sleep", record)
    return waited


async def test_the_pauses_and_the_time_limits_are_the_documented_ones():
    assert BACKOFF_SECONDS == (0.2, 0.4)
    assert notifications.ATTEMPT_SECONDS == 2.0
    assert (TIMEOUT.connect, TIMEOUT.read) == (0.5, 1.5)


async def test_two_failures_then_success_is_delivered_once(
    respx_mock: respx.MockRouter, notification_client: NotificationClient, pauses: list[float]
):
    route = respx_mock.post(URL).mock(
        side_effect=[httpx.Response(503), httpx.ConnectError("refused"), httpx.Response(202)]
    )

    assert await notification_client.task_completed("a@example.com", "Ship it") is True

    assert route.call_count == 3
    assert pauses == [0.2, 0.4]


async def test_three_failures_give_up_and_return_false(
    respx_mock: respx.MockRouter,
    notification_client: NotificationClient,
    pauses: list[float],
    caplog: pytest.LogCaptureFixture,
):
    route = respx_mock.post(URL).respond(503)

    with caplog.at_level(logging.WARNING, logger="app.notifications"):
        assert await notification_client.task_completed("a@example.com", SECRET_TITLE) is False

    assert route.call_count == 3  # never a fourth
    assert pauses == [0.2, 0.4]  # no pause after the last attempt
    messages = [record.getMessage() for record in caplog.records]
    assert len(messages) == 4  # one line per failed attempt, one for giving up
    assert "given up after 3 attempts" in messages[-1]
    assert SECRET_TITLE not in caplog.text and "a@example.com" not in caplog.text


@pytest.mark.parametrize("status", [400, 401, 404, 422, 429])
async def test_a_4xx_is_not_retried(
    respx_mock: respx.MockRouter,
    notification_client: NotificationClient,
    pauses: list[float],
    status: int,
):
    route = respx_mock.post(URL).respond(status)

    assert await notification_client.task_completed("a@example.com", "Ship it") is False

    assert route.call_count == 1 and pauses == []


async def test_a_timeout_is_retried_and_gives_up(
    respx_mock: respx.MockRouter, notification_client: NotificationClient, pauses: list[float]
):
    route = respx_mock.post(URL).mock(side_effect=httpx.ReadTimeout("too slow"))

    assert await notification_client.task_completed("a@example.com", "Ship it") is False

    assert route.call_count == 3


async def test_an_attempt_is_cut_off_by_the_total_budget(
    respx_mock: respx.MockRouter,
    notification_client: NotificationClient,
    pauses: list[float],
    monkeypatch: pytest.MonkeyPatch,
):
    attempts: list[httpx.Request] = []

    async def stalls(request: httpx.Request) -> httpx.Response:
        attempts.append(request)
        await asyncio.Event().wait()  # never answers; only the budget ends this attempt
        return httpx.Response(202)

    monkeypatch.setattr(notifications, "ATTEMPT_SECONDS", 0.05)
    respx_mock.post(URL).mock(side_effect=stalls)

    assert await notification_client.task_completed("a@example.com", "Ship it") is False

    assert len(attempts) == 3  # each stalled attempt was cut off, then retried


async def test_an_unexpected_error_is_logged_and_never_raised(
    respx_mock: respx.MockRouter,
    notification_client: NotificationClient,
    caplog: pytest.LogCaptureFixture,
):
    respx_mock.post(URL).mock(side_effect=RuntimeError("a bug, not a network problem"))

    assert await notification_client.task_completed("a@example.com", "Ship it") is False

    assert "failed unexpectedly" in caplog.text


async def test_a_notification_is_posted_once(
    respx_mock: respx.MockRouter, notification_client: NotificationClient
):
    route = respx_mock.post(URL).respond(202)

    assert await notification_client.task_completed("a@example.com", "Ship it") is True

    assert route.call_count == 1
    sent = json.loads(route.calls.last.request.content)
    assert sent == {"user_email": "a@example.com", "message": 'Task "Ship it" is done'}
