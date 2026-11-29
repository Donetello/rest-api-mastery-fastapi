"""Lab 7: PostgreSQL and SQLAlchemy: GET /tasks, POST /tasks and GET /tasks/{id} use the database."""

import asyncio

import asyncpg
import httpx
import pytest

LAB = 7
TASKREAD_FIELDS = {"id", "title", "description", "status", "priority", "due_date", "created_at", "updated_at"}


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


def create_task(api: httpx.Client, **fields) -> dict:
    """Each check makes its own task, so no check depends on another's rows."""
    resp = api.post("/api/v1/tasks", json={"title": "Check task", **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_created_task_is_a_row_in_postgres(api, lab_env):
    task = create_task(api, title="  Stored for real  ", description="in a table", priority="high")
    assert set(task) == TASKREAD_FIELDS
    rows = sql(lab_env, "SELECT title, description, status, priority FROM tasks WHERE id = $1", task["id"])
    assert len(rows) == 1
    assert tuple(rows[0]) == ("Stored for real", "in a table", "todo", "high")


def test_get_by_id_reads_from_db(api, lab_env):
    task = create_task(api, title="Before")
    sql(lab_env, "UPDATE tasks SET title = $1 WHERE id = $2", "Changed behind the API's back", task["id"])
    resp = api.get(f"/api/v1/tasks/{task['id']}")
    assert resp.status_code == 200
    assert resp.json()["title"] == "Changed behind the API's back"
    listed = {t["id"]: t["title"] for t in api.get("/api/v1/tasks").json()}
    assert listed[task["id"]] == "Changed behind the API's back"
    assert api.get("/api/v1/tasks/999999").status_code == 404


def test_timestamps_set_by_database(api, lab_env):
    rows = sql(
        lab_env,
        "INSERT INTO tasks (title, status, priority) VALUES ('Inserted by SQL', 'done', 'low') RETURNING id, created_at, updated_at",
    )
    inserted = rows[0]
    assert inserted["created_at"] is not None and inserted["updated_at"] is not None
    assert inserted["created_at"].tzinfo is not None
    task = api.get(f"/api/v1/tasks/{inserted['id']}").json()
    assert (task["title"], task["status"], task["priority"]) == ("Inserted by SQL", "done", "low")
    assert task["created_at"].endswith("Z") or task["created_at"].endswith("+00:00")
    created = create_task(api)
    assert created["created_at"] and created["updated_at"]


def test_columns_are_timestamptz_and_plain_strings(api, lab_env):
    columns = sql(lab_env, "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = 'tasks'")
    types = {row["column_name"]: row["data_type"] for row in columns}
    assert types["created_at"] == "timestamp with time zone"
    assert types["updated_at"] == "timestamp with time zone"
    assert types["status"] == "character varying"
    assert types["priority"] == "character varying"
    assert set(types) == {"id", "title", "description", "status", "priority", "due_date", "created_at", "updated_at"}


def test_create_keeps_the_validation_and_location_from_lab_6(api):
    resp = api.post("/api/v1/tasks", json={"title": "Write the lab", "status": "in_progress"})
    assert resp.status_code == 201
    task = resp.json()
    assert resp.headers["location"] == f"/api/v1/tasks/{task['id']}"
    assert task["status"] == "in_progress"
    assert api.get(resp.headers["location"]).json() == task
    assert api.post("/api/v1/tasks", json={"title": "   "}).status_code == 422
    assert api.post("/api/v1/tasks", json={"title": "x", "status": "banana"}).status_code == 422
    assert api.get("/api/v1/tasks/abc").status_code == 422


def test_list_filters_by_status(api):
    todo = create_task(api, status="todo")
    done = create_task(api, status="done")
    done_ids = [t["id"] for t in api.get("/api/v1/tasks", params={"status": "done"}).json()]
    assert done["id"] in done_ids and todo["id"] not in done_ids
    assert api.get("/api/v1/tasks", params={"status": "banana"}).status_code == 422


@pytest.mark.parametrize("method", ["put", "patch"])
def test_put_returns_501_for_now(api, method):
    task = create_task(api)
    resp = getattr(api, method)(f"/api/v1/tasks/{task['id']}", json={"title": "Changed"})
    assert resp.status_code == 501
    assert "lab 8" in resp.json()["detail"]
    assert api.get(f"/api/v1/tasks/{task['id']}").json()["title"] == "Check task"


def test_delete_returns_501_for_now(api):
    task = create_task(api)
    assert api.delete(f"/api/v1/tasks/{task['id']}").status_code == 501
    assert api.get(f"/api/v1/tasks/{task['id']}").status_code == 200


def test_health_still_ok(api):
    resp = api.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_awkward_input_gives_4xx_never_500(api):
    # Sent as raw JSON text: the escapes become a NUL and a lone surrogate on the server.
    for escaped in ("a\\u0000b", "a\\ud800b"):
        for raw in ('{"title": "%s"}' % escaped, '{"title": "x", "description": "%s"}' % escaped):
            resp = api.post("/api/v1/tasks", content=raw, headers={"content-type": "application/json"})
            assert resp.status_code == 422, (raw, resp.text)
    for raw in ('{"title": "x", "status": "a%s"}' % ("\\ud800"), '{"title": "x", "a%s": 1}' % ("\\ud800")):
        resp = api.post("/api/v1/tasks", content=raw, headers={"content-type": "application/json"})
        assert resp.status_code == 422, (raw, resp.text)
    for task_id in ("0", "-1", "99999999999999999999", "abc"):
        assert 400 <= api.get(f"/api/v1/tasks/{task_id}").status_code < 500
