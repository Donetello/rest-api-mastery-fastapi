import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.models.task import Task
from app.models.user import User
from tests.factories import make_task

TASKS = "/api/v1/tasks"
EXPORTS = "/api/v1/tasks/exports"


async def test_user_cannot_change_or_delete_another_users_task(
    other_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    task = await make_task(session, user, title="Mine")
    url = f"{TASKS}/{task.id}"

    put = await other_client.put(url, json={"title": "Stolen"})
    patch = await other_client.patch(url, json={"title": "Stolen"})
    delete = await other_client.delete(url)

    assert (put.status_code, patch.status_code, delete.status_code) == (404, 404, 404)
    await session.refresh(task)
    assert task.title == "Mine"
    assert await session.get(Task, task.id) is not None


async def test_another_users_tasks_never_show_up_in_a_list(
    other_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    await make_task(session, user)

    page = (await other_client.get(TASKS)).json()

    assert page["items"] == [] and page["total"] == 0


async def test_the_owner_id_in_a_body_is_refused_not_obeyed(
    other_client: httpx.AsyncClient, user: User
):
    response = await other_client.post(TASKS, json={"title": "Sneaky", "owner_id": user.id})

    assert response.status_code == 422


async def test_another_users_export_is_404(
    auth_client: httpx.AsyncClient, other_client: httpx.AsyncClient
):
    export = (await auth_client.post(EXPORTS)).json()

    for path in (f"{EXPORTS}/{export['id']}", f"{EXPORTS}/{export['id']}/download"):
        assert (await other_client.get(path)).status_code == 404
        assert (await auth_client.get(path)).status_code == 200


async def test_an_export_holds_only_the_callers_tasks(
    auth_client: httpx.AsyncClient,
    other_client: httpx.AsyncClient,
    session: AsyncSession,
    user: User,
    other_user: User,
):
    await make_task(session, user, title="Una's task")
    await make_task(session, other_user, title="Otto's secret")

    theirs = (await other_client.post(EXPORTS)).json()
    mine = (await auth_client.post(EXPORTS)).json()
    their_csv = (await other_client.get(f"{EXPORTS}/{theirs['id']}/download")).text
    my_csv = (await auth_client.get(f"{EXPORTS}/{mine['id']}/download")).text

    assert "Otto's secret" in their_csv and "Una's task" not in their_csv
    assert "Una's task" in my_csv and "Otto's secret" not in my_csv


async def test_admin_routes_refuse_a_normal_user(auth_client: httpx.AsyncClient):
    response = await auth_client.get("/api/v1/admin/users")

    assert response.status_code == 403


async def test_a_role_in_the_token_does_not_make_an_admin(
    auth_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    """The role is read from the user's row on every request, never trusted from the token."""
    forged = create_access_token(user.id, "admin")  # a valid signature saying "admin"

    response = await auth_client.get(
        "/api/v1/admin/users", headers={"Authorization": f"Bearer {forged}"}
    )

    assert response.status_code == 403
    assert (await session.scalars(select(User).where(User.role == "admin"))).first() is None


async def test_user_cannot_read_another_users_task(
    other_client: httpx.AsyncClient, session: AsyncSession, user: User
):
    task = await make_task(session, user, title="Private")

    response = await other_client.get(f"{TASKS}/{task.id}")

    assert response.status_code == 404  # not 403: the task is not even confirmed to exist
    assert "Private" not in response.text
