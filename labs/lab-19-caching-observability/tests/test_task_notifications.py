"""When a task becomes done the notification service is told once, after the response."""

import asyncio

import httpx
import pytest
import respx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_notifier
from app.models.user import User
from app.services.notifications import NotificationClient
from tests.factories import make_task
from tests.fakes import FakeNotifier

TASKS = "/api/v1/tasks"


async def test_creating_a_done_task_notifies_once(
    auth_client: httpx.AsyncClient, fake_notifier: FakeNotifier
):
    response = await auth_client.post(TASKS, json={"title": "Already done", "status": "done"})

    assert response.status_code == 201
    assert fake_notifier.completed == [("user@example.com", "Already done")]


async def test_creating_an_open_task_notifies_nobody(
    auth_client: httpx.AsyncClient, fake_notifier: FakeNotifier
):
    await auth_client.post(TASKS, json={"title": "Still to do"})

    assert fake_notifier.completed == []


async def test_patching_a_task_to_done_notifies_once(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User, fake_notifier: FakeNotifier
):
    task = await make_task(session, user, title="Finish me")

    response = await auth_client.patch(f"{TASKS}/{task.id}", json={"status": "done"})

    assert response.status_code == 200
    assert fake_notifier.completed == [("user@example.com", "Finish me")]


async def test_putting_a_task_to_done_notifies_once(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User, fake_notifier: FakeNotifier
):
    task = await make_task(session, user, title="Replace me")

    await auth_client.put(f"{TASKS}/{task.id}", json={"title": "Replaced", "status": "done"})

    assert fake_notifier.completed == [("user@example.com", "Replaced")]  # the new title


async def test_nothing_is_sent_when_the_task_was_already_done(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User, fake_notifier: FakeNotifier
):
    task = await make_task(session, user, status="done")

    await auth_client.patch(f"{TASKS}/{task.id}", json={"status": "done"})
    await auth_client.patch(f"{TASKS}/{task.id}", json={"title": "Renamed"})
    await auth_client.put(f"{TASKS}/{task.id}", json={"title": "Replaced", "status": "done"})

    assert fake_notifier.completed == []


async def test_nothing_is_sent_when_the_task_does_not_become_done(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User, fake_notifier: FakeNotifier
):
    task = await make_task(session, user)

    await auth_client.patch(f"{TASKS}/{task.id}", json={"status": "in_progress"})
    await auth_client.patch(f"{TASKS}/{task.id}", json={"title": "Renamed"})

    assert fake_notifier.completed == []


async def test_nothing_is_sent_when_the_request_fails(
    auth_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    session: AsyncSession,
    user: User,
    fake_notifier: FakeNotifier,
):
    url = f"{TASKS}/{(await make_task(session, user)).id}"  # a failed request expires loaded rows

    invalid = await auth_client.patch(url, json={"status": "finished"})
    foreign = await other_client.patch(url, json={"status": "done"})

    assert (invalid.status_code, foreign.status_code) == (422, 404)
    assert fake_notifier.completed == []


async def test_a_dead_notification_service_does_not_fail_the_request(
    auth_client: httpx.AsyncClient,
    app_under_test: FastAPI,
    session: AsyncSession,
    user: User,
    respx_mock: respx.MockRouter,
    monkeypatch: pytest.MonkeyPatch,
):
    async def no_pause(seconds: float) -> None:
        pass

    monkeypatch.setattr(asyncio, "sleep", no_pause)
    route = respx_mock.post("http://notify.test/notifications").mock(
        side_effect=httpx.ConnectError("refused")
    )
    task = await make_task(session, user)

    async with httpx.AsyncClient(base_url="http://notify.test") as http:
        app_under_test.dependency_overrides[get_notifier] = lambda: NotificationClient(http)
        response = await auth_client.patch(f"{TASKS}/{task.id}", json={"status": "done"})

    assert response.status_code == 200
    assert response.json()["status"] == "done"  # saved, whatever happened to the notification
    assert route.call_count == 3
