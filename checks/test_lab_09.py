"""Lab 9: relational modelling and migrations: users own tasks, Alembic builds the schema."""

import asyncio
import json
import uuid

import asyncpg
import httpx

from harness import lab_dir, run_in_lab

LAB = 9
USER_FIELDS = {"id", "email", "full_name", "created_at"}
TASK_FIELDS = {
    "id", "title", "description", "status", "priority", "due_date",
    "completed_at", "owner_id", "created_at", "updated_at",
}
UNKNOWN_USER = 2_147_483_647

# Runs inside a temporary copy of the lab (see run_python): alembic, seed and table listing helpers.
SCRIPT_HELPERS = """
import asyncio, json, os, subprocess, sys
import asyncpg

def run(*args):
    result = subprocess.run([sys.executable, *args], capture_output=True, text=True)
    return result.returncode

async def query(sql):
    connection = await asyncpg.connect(
        host="127.0.0.1", port=int(os.environ["DB_PORT"]), user="taskapi", password="taskapi", database="taskapi"
    )
    try:
        return [list(row.values()) for row in await connection.fetch(sql)]
    finally:
        await connection.close()

def rows(sql):
    return asyncio.run(query(sql))

def tables():
    return [row[0] for row in rows("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY 1")]
"""


def sql(lab_env: dict[str, str], query: str, *args):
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


def run_python(code: str) -> dict:
    """Run a script in a fresh copy of the lab (database up, migrated to head); return what it printed as JSON."""
    result = run_in_lab(LAB, ["uv", "run", "python", "-c", SCRIPT_HELPERS + code])
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout.strip().splitlines()[-1])


def create_user(api: httpx.Client, **fields) -> dict:
    """Each check makes its own user, with an address nobody else uses."""
    body = {"email": f"user-{uuid.uuid4().hex[:12]}@example.com", "full_name": "Check User", **fields}
    resp = api.post("/api/v1/users", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def create_task(api: httpx.Client, owner_id: int, **fields) -> dict:
    resp = api.post("/api/v1/tasks", json={"title": "Check task", "owner_id": owner_id, **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_migrations_are_rerunnable():
    out = run_python(
        """
codes = [run("-m", "alembic", "upgrade", "head"), run("-m", "alembic", "upgrade", "head")]
print(json.dumps({"codes": codes, "version": rows("SELECT version_num FROM alembic_version"), "tables": tables()}))
"""
    )
    assert out["codes"] == [0, 0]
    assert out["version"] == [["0002"]]
    assert out["tables"] == ["alembic_version", "tasks", "users"]


def test_downgrade_to_base_and_back():
    out = run_python(
        """
down_code = run("-m", "alembic", "downgrade", "base")
after_down = tables()
up_code = run("-m", "alembic", "upgrade", "head")
print(json.dumps({"down": down_code, "after_down": after_down, "up": up_code, "after_up": tables()}))
"""
    )
    assert out["down"] == 0
    assert out["after_down"] == ["alembic_version"]  # only Alembic's own bookkeeping is left
    assert out["up"] == 0
    assert out["after_up"] == ["alembic_version", "tasks", "users"]


def test_task_requires_existing_owner(api, lab_env):
    before = sql(lab_env, "SELECT count(*) AS n FROM tasks")[0]["n"]
    resp = api.post("/api/v1/tasks", json={"title": "Orphan", "owner_id": UNKNOWN_USER})
    assert resp.status_code == 422, resp.text
    assert "owner_id" in resp.text
    assert api.post("/api/v1/tasks", json={"title": "No owner"}).status_code == 422
    for bad_owner in (0, -1, 99999999999999999999, "abc", None):
        assert api.post("/api/v1/tasks", json={"title": "Bad", "owner_id": bad_owner}).status_code == 422
    task = create_task(api, create_user(api)["id"])
    put = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "Moved", "owner_id": UNKNOWN_USER})
    assert put.status_code == 422, put.text
    assert "owner_id" in put.text
    assert api.get(f"/api/v1/tasks/{task['id']}").json() == task  # the failed PUT changed nothing
    assert sql(lab_env, "SELECT count(*) AS n FROM tasks")[0]["n"] == before + 1  # only the good task
    assert api.get("/api/v1/tasks").status_code == 200  # and the API carries on


def test_owner_is_set_on_create_replace_and_never_patched(api):
    alice, bob = create_user(api), create_user(api)
    task = create_task(api, alice["id"])
    assert task["owner_id"] == alice["id"]
    assert set(task) == TASK_FIELDS
    assert api.patch(f"/api/v1/tasks/{task['id']}", json={"owner_id": bob["id"]}).status_code == 422
    assert api.put(f"/api/v1/tasks/{task['id']}", json={"title": "No owner"}).status_code == 422
    moved = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "Now Bob's", "owner_id": bob["id"]})
    assert moved.status_code == 200
    assert moved.json()["owner_id"] == bob["id"]


def test_duplicate_email_rejected_409(api, lab_env):
    first = create_user(api)
    assert set(first) == USER_FIELDS
    resp = api.post("/api/v1/users", json={"email": first["email"], "full_name": "Someone Else"})
    assert resp.status_code == 409, resp.text
    assert "email" in resp.json()["detail"].lower()
    assert sql(lab_env, "SELECT count(*) AS n FROM users WHERE email = $1", first["email"])[0]["n"] == 1


def test_email_is_case_insensitive(api, lab_env):
    name = uuid.uuid4().hex[:12]
    created = api.post("/api/v1/users", json={"email": f"  {name.upper()}@Example.COM ", "full_name": "Mixed Case"})
    assert created.status_code == 201, created.text
    assert created.json()["email"] == f"{name}@example.com"  # trimmed and lower-cased
    stored = sql(lab_env, "SELECT email FROM users WHERE id = $1", created.json()["id"])
    assert stored[0]["email"] == f"{name}@example.com"
    again = api.post("/api/v1/users", json={"email": f"{name}@EXAMPLE.com", "full_name": "Other"})
    assert again.status_code == 409


def test_bad_user_input_is_a_4xx(api):
    good = {"email": f"{uuid.uuid4().hex[:12]}@example.com", "full_name": "Good"}
    for change in (
        {"email": "not-an-email"}, {"email": ""}, {"email": None}, {"full_name": ""}, {"full_name": "x" * 101},
        {"full_name": "a\u0000b"}, {"full_name": None}, {"role": "admin"}, {"password": "secret"},
    ):
        assert api.post("/api/v1/users", json={**good, **change}).status_code == 422, change
    raw = '{"email": "%s", "full_name": "a\\ud800b"}' % good["email"]  # a lone surrogate, as raw JSON text
    assert api.post("/api/v1/users", content=raw, headers={"content-type": "application/json"}).status_code == 422
    assert api.post("/api/v1/users", json=good).status_code == 201  # nothing above stored anything


def test_deleting_user_cascades_tasks(api, lab_env):
    doomed, survivor = create_user(api), create_user(api)
    doomed_tasks = [create_task(api, doomed["id"]) for _ in range(2)]
    kept = create_task(api, survivor["id"])
    sql(lab_env, "DELETE FROM users WHERE id = $1", doomed["id"])  # direct SQL: the database does the cascade
    assert sql(lab_env, "SELECT id FROM tasks WHERE owner_id = $1", doomed["id"]) == []
    for task in doomed_tasks:
        assert api.get(f"/api/v1/tasks/{task['id']}").status_code == 404
    assert api.get(f"/api/v1/tasks/{kept['id']}").json() == kept


def test_user_tasks_lists_only_that_users_tasks(api):
    alice, bob, nobody = create_user(api), create_user(api), create_user(api)
    alices = [create_task(api, alice["id"], title=f"Alice {n}") for n in range(2)]
    bobs = create_task(api, bob["id"], title="Bob 1")
    listed = api.get(f"/api/v1/users/{alice['id']}/tasks")
    assert listed.status_code == 200
    assert listed.json() == alices
    assert api.get(f"/api/v1/users/{bob['id']}/tasks").json() == [bobs]
    assert api.get(f"/api/v1/users/{nobody['id']}/tasks").json() == []
    everyone = [task["id"] for task in api.get("/api/v1/tasks").json()]  # the plain list still shows all
    assert {*(t["id"] for t in alices), bobs["id"]} <= set(everyone)
    assert api.get(f"/api/v1/users/{UNKNOWN_USER}/tasks").status_code == 404
    for user_id in ("0", "-1", "99999999999999999999", "abc"):
        assert api.get(f"/api/v1/users/{user_id}/tasks").status_code == 422


def test_completed_at_set_and_cleared(api):
    owner = create_user(api)["id"]
    task = create_task(api, owner)
    assert task["completed_at"] is None
    done = api.patch(f"/api/v1/tasks/{task['id']}", json={"status": "done"}).json()
    assert done["completed_at"] is not None
    again = api.patch(f"/api/v1/tasks/{task['id']}", json={"title": "Still done"}).json()
    assert again["completed_at"] == done["completed_at"]  # only leaving "done" clears it
    reopened = api.patch(f"/api/v1/tasks/{task['id']}", json={"status": "in_progress"}).json()
    assert reopened["completed_at"] is None
    replaced = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "Via PUT", "owner_id": owner, "status": "done"})
    assert replaced.json()["completed_at"] is not None
    cleared = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "Via PUT", "owner_id": owner})
    assert cleared.json()["completed_at"] is None  # PUT without a status means "todo"
    born_done = create_task(api, owner, status="done")
    assert born_done["completed_at"] is not None
    assert api.get(f"/api/v1/tasks/{born_done['id']}").json() == born_done


def test_client_cannot_send_completed_at(api):
    owner = create_user(api)["id"]
    stamp = "2020-01-01T00:00:00Z"
    assert api.post("/api/v1/tasks", json={"title": "x", "owner_id": owner, "completed_at": stamp}).status_code == 422
    task = create_task(api, owner)
    assert api.patch(f"/api/v1/tasks/{task['id']}", json={"completed_at": stamp}).status_code == 422
    put = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "x", "owner_id": owner, "completed_at": stamp})
    assert put.status_code == 422


def test_seed_is_idempotent():
    out = run_python(
        """
codes = [run("-m", "app.seed"), run("-m", "app.seed")]
print(json.dumps({
    "codes": codes,
    "per_owner": rows("SELECT u.email, count(t.id) FROM users u LEFT JOIN tasks t ON t.owner_id = u.id GROUP BY u.email ORDER BY u.email"),
    "statuses": rows("SELECT DISTINCT status FROM tasks ORDER BY 1"),
    "priorities": rows("SELECT DISTINCT priority FROM tasks ORDER BY 1"),
    "due_dates": rows("SELECT count(DISTINCT due_date) FROM tasks"),
    "bad_stamps": rows("SELECT count(*) FROM tasks WHERE (status = 'done') <> (completed_at IS NOT NULL)"),
}))
"""
    )
    assert out["codes"] == [0, 0]
    assert out["per_owner"] == [["admin@example.com", 2], ["alice@example.com", 5], ["bob@example.com", 5]]
    assert out["statuses"] == [["done"], ["in_progress"], ["todo"]]
    assert out["priorities"] == [["high"], ["low"], ["medium"]]
    assert out["due_dates"][0][0] >= 5  # a spread of due dates (tasks without one do not count)
    assert out["bad_stamps"] == [[0]]  # every done task has a completed_at, no other task does


def test_no_create_all_in_app():
    lab = lab_dir(LAB)
    sources = [*(lab / "app").rglob("*.py"), *(lab / "migrations").rglob("*.py")]
    assert sources
    for source in sources:
        text = source.read_text(encoding="utf-8")
        assert "create_all" not in text, source
        assert "fail_after" not in text, source


def test_bulk_route_is_gone(api):
    assert "/api/v1/tasks/bulk" not in api.get("/openapi.json").json()["paths"]
    resp = api.post("/api/v1/tasks/bulk", json=[{"title": "x", "owner_id": 1}])
    assert resp.status_code in (404, 405)
