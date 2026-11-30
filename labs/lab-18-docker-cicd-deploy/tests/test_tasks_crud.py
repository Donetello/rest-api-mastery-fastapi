from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from tests.factories import make_task

TASKS = "/api/v1/tasks"
NEXT_MONTH = (datetime.now(UTC) + timedelta(days=30)).date().isoformat()


async def test_get_one_task(auth_client: httpx.AsyncClient, session: AsyncSession, user: User):
    task = await make_task(session, user, title="Read me", description="Details")

    response = await auth_client.get(f"{TASKS}/{task.id}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == task.id and body["title"] == "Read me" and body["owner_id"] == user.id
    assert set(body) == {
        "id", "title", "description", "status", "priority", "due_date",
        "completed_at", "owner_id", "created_at", "updated_at",
    }  # fmt: skip


async def test_missing_task_is_404_with_a_problem_document(auth_client: httpx.AsyncClient):
    response = await auth_client.get(f"{TASKS}/123456")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["detail"] == "Task not found"


@pytest.mark.parametrize("task_id", ["0", "-1", "abc", "2147483648", "99999999999999999999"])
async def test_a_bad_task_id_is_422_never_500(auth_client: httpx.AsyncClient, task_id: str):
    for method in ("get", "put", "patch", "delete"):
        response = await auth_client.request(method, f"{TASKS}/{task_id}")

        assert response.status_code == 422, method


async def test_create_task_defaults(auth_client: httpx.AsyncClient):
    response = await auth_client.post(TASKS, json={"title": "  Padded title  "})

    body = response.json()
    assert body["title"] == "Padded title"  # surrounding spaces are removed
    assert (body["status"], body["priority"]) == ("todo", "medium")
    assert body["description"] is None and body["due_date"] is None and body["completed_at"] is None


async def test_creating_a_done_task_sets_completed_at(auth_client: httpx.AsyncClient):
    response = await auth_client.post(TASKS, json={"title": "Already finished", "status": "done"})

    assert response.json()["completed_at"] is not None


async def test_put_replaces_every_field(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    task = await make_task(session, user, description="old", priority="high")

    response = await auth_client.put(f"{TASKS}/{task.id}", json={"title": "Replaced"})

    body = response.json()
    assert response.status_code == 200
    assert body["title"] == "Replaced"
    assert body["description"] is None and body["priority"] == "medium"  # omitted means default


async def test_patch_changes_only_what_was_sent(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    task = await make_task(session, user, title="Keep", description="Keep too", priority="high")

    response = await auth_client.patch(f"{TASKS}/{task.id}", json={"status": "in_progress"})

    body = response.json()
    assert response.status_code == 200
    assert (body["title"], body["description"], body["priority"]) == ("Keep", "Keep too", "high")
    assert body["status"] == "in_progress"


async def test_patch_can_clear_a_nullable_field_but_not_a_required_one(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    task = await make_task(session, user, description="to be removed")

    cleared = await auth_client.patch(f"{TASKS}/{task.id}", json={"description": None})
    refused = await auth_client.patch(f"{TASKS}/{task.id}", json={"title": None})

    assert cleared.json()["description"] is None
    assert refused.status_code == 422


async def test_completed_at_follows_the_status(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    task = await make_task(session, user)

    done = (await auth_client.patch(f"{TASKS}/{task.id}", json={"status": "done"})).json()
    still_done = (await auth_client.patch(f"{TASKS}/{task.id}", json={"title": "Renamed"})).json()
    reopened = (await auth_client.patch(f"{TASKS}/{task.id}", json={"status": "todo"})).json()

    assert done["completed_at"] is not None
    assert still_done["completed_at"] == done["completed_at"]  # not reset by another edit
    assert reopened["completed_at"] is None


async def test_delete_removes_the_task(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    task = await make_task(session, user)

    deleted = await auth_client.delete(f"{TASKS}/{task.id}")
    after = await auth_client.get(f"{TASKS}/{task.id}")

    assert deleted.status_code == 204 and deleted.content == b""
    assert after.status_code == 404


async def test_every_task_route_needs_a_token(client: httpx.AsyncClient):
    one = f"{TASKS}/1"
    routes = [("get", TASKS), ("post", TASKS)]
    routes += [("get", one), ("put", one), ("patch", one), ("delete", one)]
    for method, path in routes:
        response = await client.request(method, path)

        assert response.status_code == 401, (method, path)


async def test_tasks_are_rate_limited_per_user(
    auth_client: httpx.AsyncClient, other_client: httpx.AsyncClient
):
    for _ in range(30):
        assert (await auth_client.get(TASKS)).status_code == 200

    blocked = await auth_client.get(TASKS)
    neighbour = await other_client.get(TASKS)

    assert blocked.status_code == 429
    assert blocked.json()["type"].endswith("/rate-limited")
    assert neighbour.status_code == 200  # the limit belongs to the user, not to everyone


async def test_create_task_returns_201_and_location(auth_client: httpx.AsyncClient, user: User):
    response = await auth_client.post(
        TASKS, json={"title": "Write the tests", "priority": "high", "due_date": NEXT_MONTH}
    )

    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"/api/v1/tasks/{body['id']}"
    assert body["title"] == "Write the tests"
    assert body["owner_id"] == user.id
    assert (await auth_client.get(response.headers["location"])).json() == body


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "title"),
        ({"title": ""}, "title"),
        ({"title": "   "}, "title"),
        ({"title": "x" * 201}, "title"),
        ({"title": "ok", "status": "finished"}, "status"),
        ({"title": "ok", "priority": "urgent"}, "priority"),
        ({"title": "ok", "due_date": "2000-01-01"}, "due_date"),
        ({"title": "ok", "due_date": "tomorrow"}, "due_date"),
        ({"title": "ok", "owner_id": 1}, "owner_id"),
        ({"title": "null\x00byte"}, "title"),
    ],
)
async def test_create_task_rejects_bad_input(
    auth_client: httpx.AsyncClient, body: dict, field: str
):
    response = await auth_client.post(TASKS, json=body)

    assert response.status_code == 422
    assert [error["field"] for error in response.json()["errors"]] == [field]
