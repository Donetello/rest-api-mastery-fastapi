"""Lab 12: authorization: every task belongs to its owner (404 for anyone else), the client no
longer names the owner, `role` is never accepted from a request body, and /admin/users is admin-only."""

import ast
import asyncio
import re
import uuid

import asyncpg
import httpx
import jwt

from harness import lab_dir, run_in_lab
from helpers import auth_headers, problem, register

LAB = 12
TYPE_FORBIDDEN = "https://taskapi.example/problems/forbidden"
USER_READ_FIELDS = {"id", "email", "full_name", "role", "created_at"}
OWASP_COLUMNS = ["Risk", "Where it could hit this API", "What we built", "Which lab"]
OWASP_NAMES = [
    "Broken Object Level Authorization",
    "Broken Authentication",
    "Broken Object Property Level Authorization",
    "Unrestricted Resource Consumption",
    "Broken Function Level Authorization",
    "Unrestricted Access to Sensitive Business Flows",
    "Server Side Request Forgery",
    "Security Misconfiguration",
    "Improper Inventory Management",
    "Unsafe Consumption of APIs",
]


def sql(lab_env: dict[str, str], query: str, *args) -> list:
    """Run one statement directly against the lab's PostgreSQL (the dummy credentials of compose.yaml)."""

    async def run():
        connection = await asyncpg.connect(
            host="127.0.0.1", port=int(lab_env["DB_PORT"]), user="taskapi", password="taskapi", database="taskapi"
        )
        try:
            return await connection.fetch(query, *args)
        finally:
            await connection.close()

    return asyncio.run(run())


def new_email() -> str:
    return f"user-{uuid.uuid4().hex[:12]}@example.com"


def new_user(api: httpx.Client) -> tuple[dict, dict[str, str]]:
    """Register a user and log in: the user as the API returns it, and its Authorization header."""
    user = register(api, new_email())
    return user, auth_headers(api, user["email"])


def make_admin(api: httpx.Client, lab_env: dict[str, str]) -> tuple[dict, dict[str, str]]:
    """No API promotes a user (on purpose): the check does it in SQL, as the README says to."""
    user = register(api, new_email())
    sql(lab_env, "UPDATE users SET role = 'admin' WHERE id = $1", user["id"])
    return user, auth_headers(api, user["email"])


def add_task(api: httpx.Client, headers: dict[str, str], title: str) -> dict:
    resp = api.post("/api/v1/tasks", json={"title": title}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_user_sees_only_own_tasks_in_list(api):
    (_, alice), (_, bob) = new_user(api), new_user(api)
    mine = [add_task(api, alice, f"Alice {n}") for n in range(2)]
    theirs = add_task(api, bob, "Bob only")
    assert api.get("/api/v1/tasks", headers=alice).json() == mine
    assert api.get("/api/v1/tasks", headers=bob).json() == [theirs]
    assert api.get("/api/v1/tasks", params={"status": "todo"}, headers=bob).json() == [theirs]
    assert api.get("/api/v1/tasks", params={"status": "done"}, headers=bob).json() == []


def test_other_users_task_get_put_patch_delete_all_404(api):
    (_, alice), (_, bob) = new_user(api), new_user(api)
    task = add_task(api, alice, "Alice's secret")
    path = f"/api/v1/tasks/{task['id']}"
    missing = "/api/v1/tasks/2147483647"  # a valid id that no task has

    def attempt(method: str, url: str) -> httpx.Response:
        body = {"title": "Hijacked", "status": "done"}
        return api.request(method, url, json=None if method in ("GET", "DELETE") else body, headers=bob)

    for method in ("GET", "PUT", "PATCH", "DELETE"):
        other, nothing = attempt(method, path), attempt(method, missing)
        assert other.status_code == 404, (method, other.text)
        # The same status and body as a task that does not exist: only the path differs.
        assert problem(other) == {**problem(nothing), "instance": path}, method
    assert api.get(path, headers=alice).json() == task  # nothing changed, nothing was deleted


def test_owner_id_in_body_is_rejected_422(api):
    (alice_user, alice), (bob_user, _) = new_user(api), new_user(api)
    task = add_task(api, alice, "Mine")
    for owner in (alice_user["id"], bob_user["id"]):  # even naming yourself is refused
        for method, url in (("POST", "/api/v1/tasks"), ("PUT", f"/api/v1/tasks/{task['id']}")):
            resp = api.request(method, url, json={"title": "Sneaky", "owner_id": owner}, headers=alice)
            body = problem(resp)
            assert resp.status_code == 422, (method, resp.text)
            assert [error["field"] for error in body["errors"]] == ["owner_id"]
    patch = api.patch(f"/api/v1/tasks/{task['id']}", json={"owner_id": bob_user["id"]}, headers=alice)
    assert patch.status_code == 422
    assert api.get(f"/api/v1/tasks/{task['id']}", headers=alice).json() == task


def test_register_with_role_admin_is_rejected_422(api):
    email = new_email()
    body = {"email": email, "password": "Password123!", "full_name": "Mallory", "role": "admin"}
    resp = api.post("/api/v1/auth/register", json=body)
    assert resp.status_code == 422, resp.text
    assert [error["field"] for error in problem(resp)["errors"]] == ["role"]
    # Nothing was created: the same e-mail registers normally, as a plain user.
    user = register(api, email)
    assert set(user) == USER_READ_FIELDS
    assert user["role"] == "user"
    assert api.get("/api/v1/users/me", headers=auth_headers(api, email)).json() == user


def test_created_task_belongs_to_caller(api):
    (alice_user, alice), (bob_user, bob) = new_user(api), new_user(api)
    task = add_task(api, alice, "Whose is this?")
    assert task["owner_id"] == alice_user["id"]
    replaced = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "Replaced"}, headers=alice)
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["owner_id"] == alice_user["id"]
    assert add_task(api, bob, "Bob's")["owner_id"] == bob_user["id"]


def test_user_tasks_route_is_removed(api):
    user, headers = new_user(api)
    assert api.get(f"/api/v1/users/{user['id']}/tasks", headers=headers).status_code == 404


def test_admin_route_403_for_user(api):
    _, headers = new_user(api)
    resp = api.get("/api/v1/admin/users", headers=headers)
    body = problem(resp)
    assert resp.status_code == 403, resp.text
    assert body["type"] == TYPE_FORBIDDEN
    assert body["title"] == "Forbidden"
    assert body["status"] == 403
    assert body["instance"] == "/api/v1/admin/users"


def test_admin_route_200_for_admin(api, lab_env):
    user, _ = new_user(api)
    admin, headers = make_admin(api, lab_env)
    resp = api.get("/api/v1/admin/users", headers=headers)
    assert resp.status_code == 200, resp.text
    users = {item["id"]: item for item in resp.json()}
    assert all(set(item) == USER_READ_FIELDS for item in users.values())
    assert users[user["id"]]["role"] == "user"
    assert users[admin["id"]]["role"] == "admin"
    assert "hashed_password" not in resp.text and "argon2" not in resp.text


def test_admin_route_401_without_token(api):
    for headers in ({}, {"Authorization": "Bearer garbage"}):
        resp = api.get("/api/v1/admin/users", headers=headers)
        assert resp.status_code == 401, resp.text
        assert problem(resp)["title"] == "Unauthorized"
        assert resp.headers["www-authenticate"] == "Bearer"


def test_admin_has_no_special_access_to_tasks(api, lab_env):
    _, alice = new_user(api)
    task = add_task(api, alice, "Alice's")
    _, admin = make_admin(api, lab_env)
    assert api.get(f"/api/v1/tasks/{task['id']}", headers=admin).status_code == 404
    assert api.delete(f"/api/v1/tasks/{task['id']}", headers=admin).status_code == 404
    assert task["id"] not in [item["id"] for item in api.get("/api/v1/tasks", headers=admin).json()]


def test_demoted_admin_loses_access_at_once(api, lab_env):
    admin, headers = make_admin(api, lab_env)  # the token below is signed after the promotion
    assert api.get("/api/v1/admin/users", headers=headers).status_code == 200
    token = headers["Authorization"].removeprefix("Bearer ")
    assert jwt.decode(token, options={"verify_signature": False})["role"] == "admin"  # informational
    # The token still says "admin", but the decision is made from the user row: demoted means 403 now.
    sql(lab_env, "UPDATE users SET role = 'user' WHERE id = $1", admin["id"])
    assert api.get("/api/v1/admin/users", headers=headers).status_code == 403
    sql(lab_env, "UPDATE users SET role = 'admin' WHERE id = $1", admin["id"])
    assert api.get("/api/v1/admin/users", headers=headers).status_code == 200


def test_owasp_table_has_ten_rows():
    text = (lab_dir(LAB) / "owasp-api-top10.md").read_text(encoding="utf-8")
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.startswith("|")
    ]
    header, separator, *items = rows
    assert header == OWASP_COLUMNS
    assert set("".join(separator)) <= set("-: ")
    assert len(items) == 10
    for number, (name, item) in enumerate(zip(OWASP_NAMES, items, strict=True), start=1):
        assert item[0] == f"API{number}:2023 {name}", item[0]
        assert all(item), item  # no empty cell
    # What this API does not address yet says so and names the lab that will.
    for number, lab in ((4, "13"), (6, "13"), (9, "16"), (10, "17"), (8, "18")):
        assert re.search(rf"\blab {lab}\b", items[number - 1][3], re.IGNORECASE), items[number - 1]


DATA_LAYER_SCRIPT = """
import asyncio

from sqlalchemy import text

from app.core.errors import NotFoundError
from app.db.session import SessionFactory, engine
from app.models.user import User
from app.repositories.tasks import TaskRepository
from app.schemas.task import TaskCreate, TaskReplace, TaskUpdate


async def main():
    async with SessionFactory() as session:
        alice = User(email="a@example.com", full_name="A", hashed_password="x")
        bob = User(email="b@example.com", full_name="B", hashed_password="x")
        session.add_all([alice, bob])
        await session.flush()
        task = await TaskRepository(session, alice.id).create(TaskCreate(title="Original"))
        task_id, alice_id, bob_id = task.id, alice.id, bob.id
        await session.commit()
    async with SessionFactory() as session:
        alices_task = await TaskRepository(session, alice_id).get(task_id)  # loaded for Alice
        bobs = TaskRepository(session, bob_id)
        assert await bobs.get(task_id) is None
        for write in (bobs.update(alices_task, TaskUpdate(title="Hijacked")),
                      bobs.replace(alices_task, TaskReplace(title="Hijacked"))):
            try:
                await write
            except NotFoundError:
                print("REFUSED")
            else:
                print("WRITTEN")
        await bobs.delete(alices_task)  # scoped too: deletes nothing
        await session.commit()
    async with SessionFactory() as session:
        rows = (await session.execute(text("SELECT title, owner_id FROM tasks"))).all()
    print("ROWS", [tuple(row) for row in rows], alice_id)
    await engine.dispose()


asyncio.run(main())
"""


def test_repository_refuses_to_write_another_users_task():
    result = run_in_lab(LAB, ["uv", "run", "python", "-c", DATA_LAYER_SCRIPT])
    assert result.returncode == 0, result.stdout + result.stderr
    lines = result.stdout.strip().splitlines()
    assert lines[:2] == ["REFUSED", "REFUSED"], result.stdout
    assert lines[2].startswith("ROWS [('Original', "), result.stdout  # unchanged, and not deleted
    assert lines[2].count("(") == 1  # exactly one task row


SEED_SCRIPT = """
import asyncio

from sqlalchemy import text

from app.db.session import SessionFactory, engine
from app.seed import seed


async def roles() -> dict[str, str]:
    async with SessionFactory() as session:
        rows = await session.execute(text("SELECT email, role FROM users"))
        return {email: role for email, role in rows}


async def main():
    await seed()
    first = await roles()
    async with SessionFactory() as session:  # an admin made by hand, and the seed admin demoted
        await session.execute(text("UPDATE users SET role = 'admin' WHERE email = 'bob@example.com'"))
        await session.execute(text("UPDATE users SET role = 'user' WHERE email = 'admin@example.com'"))
        await session.commit()
    await seed()
    print(first)
    print(await roles())
    await engine.dispose()


asyncio.run(main())
"""


def test_seed_promotes_listed_admins_and_demotes_nobody():
    result = run_in_lab(LAB, ["uv", "run", "python", "-c", SEED_SCRIPT])
    assert result.returncode == 0, result.stdout + result.stderr
    first, second = [ast.literal_eval(line) for line in result.stdout.strip().splitlines()[-2:]]
    assert first == {"alice@example.com": "user", "bob@example.com": "user", "admin@example.com": "admin"}
    # Running it again promotes the listed admin, and leaves the role Bob was given alone.
    assert second == {"alice@example.com": "user", "bob@example.com": "admin", "admin@example.com": "admin"}
