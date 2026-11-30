"""Lab 8: CRUD and transactions: PUT, PATCH, DELETE, a repository, and one commit per request."""

import asyncio
import time

import asyncpg
import httpx

from harness import free_port_environment, running_lab

LAB = 8
TASKREAD_FIELDS = {"id", "title", "description", "status", "priority", "due_date", "created_at", "updated_at"}
FAR_FUTURE = "2999-12-31"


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


def count_rows(lab_env: dict[str, str]) -> int:
    return sql(lab_env, "SELECT count(*) AS n FROM tasks")[0]["n"]


def create_task(api: httpx.Client, **fields) -> dict:
    """Each check makes its own task, so no check depends on another's rows."""
    resp = api.post("/api/v1/tasks", json={"title": "Check task", **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()


def bulk(api: httpx.Client, count: int, **params) -> httpx.Response:
    bodies = [{"title": f"Bulk {number}"} for number in range(1, count + 1)]
    return api.post("/api/v1/tasks/bulk", json=bodies, params=params)


def test_crud_round_trip(api, lab_env):
    created = api.post("/api/v1/tasks", json={"title": "Round trip", "priority": "high"})
    assert created.status_code == 201
    task = created.json()
    assert set(task) == TASKREAD_FIELDS
    assert created.headers["location"] == f"/api/v1/tasks/{task['id']}"
    assert len(sql(lab_env, "SELECT id FROM tasks WHERE id = $1", task["id"])) == 1  # committed before the reply

    assert api.get(f"/api/v1/tasks/{task['id']}").json() == task
    assert task["id"] in [t["id"] for t in api.get("/api/v1/tasks").json()]

    put = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "Replaced", "status": "done"})
    assert put.status_code == 200
    assert (put.json()["title"], put.json()["status"], put.json()["priority"]) == ("Replaced", "done", "medium")
    stored = sql(lab_env, "SELECT title, status, priority FROM tasks WHERE id = $1", task["id"])
    assert tuple(stored[0]) == ("Replaced", "done", "medium")

    patch = api.patch(f"/api/v1/tasks/{task['id']}", json={"status": "in_progress"})
    assert patch.status_code == 200
    assert api.get(f"/api/v1/tasks/{task['id']}").json() == patch.json()

    deleted = api.delete(f"/api/v1/tasks/{task['id']}")
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert sql(lab_env, "SELECT id FROM tasks WHERE id = $1", task["id"]) == []
    assert api.get(f"/api/v1/tasks/{task['id']}").status_code == 404


def test_put_replaces_omitted_fields_with_defaults(api):
    task = create_task(api, description="keep me?", status="in_progress", priority="high", due_date=FAR_FUTURE)
    resp = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "Only a title"})
    assert resp.status_code == 200
    replaced = resp.json()
    assert replaced["id"] == task["id"]
    assert replaced["created_at"] == task["created_at"]
    assert replaced["title"] == "Only a title"
    assert replaced["description"] is None
    assert replaced["status"] == "todo"
    assert replaced["priority"] == "medium"
    assert replaced["due_date"] is None
    assert api.get(f"/api/v1/tasks/{task['id']}").json() == replaced
    assert api.put(f"/api/v1/tasks/{task['id']}", json={"status": "done"}).status_code == 422  # title is required


def test_patch_keeps_omitted_fields(api):
    task = create_task(api, description="stay", priority="high", due_date=FAR_FUTURE)
    resp = api.patch(f"/api/v1/tasks/{task['id']}", json={"status": "done"})
    assert resp.status_code == 200
    patched = resp.json()
    assert patched["status"] == "done"
    for field in ("title", "description", "priority", "due_date", "created_at"):
        assert patched[field] == task[field], field
    cleared = api.patch(f"/api/v1/tasks/{task['id']}", json={"description": None, "due_date": None}).json()
    assert cleared["description"] is None and cleared["due_date"] is None
    assert cleared["status"] == "done" and cleared["priority"] == "high"
    assert api.patch(f"/api/v1/tasks/{task['id']}", json={"title": None}).status_code == 422


def test_bulk_create_is_atomic(api, lab_env):
    before = count_rows(lab_env)
    resp = bulk(api, 3, fail_after=2)
    assert resp.status_code == 500
    assert count_rows(lab_env) == before  # two rows were added to the session; none survived
    assert api.get("/api/v1/tasks").status_code == 200  # and the API carries on


def test_bulk_create_commits_all_on_success(api, lab_env):
    before = count_rows(lab_env)
    resp = bulk(api, 3)
    assert resp.status_code == 201
    created = resp.json()
    assert [t["title"] for t in created] == ["Bulk 1", "Bulk 2", "Bulk 3"]
    assert all(set(t) == TASKREAD_FIELDS for t in created)
    assert count_rows(lab_env) == before + 3
    assert api.get(f"/api/v1/tasks/{created[2]['id']}").json() == created[2]


def test_bulk_route_is_hidden_and_never_read_as_an_id(api):
    assert "/api/v1/tasks/bulk" not in api.get("/openapi.json").json()["paths"]
    assert api.get("/api/v1/tasks/bulk").status_code == 422  # a GET sees a task id, not "bulk"
    assert bulk(api, 1).status_code == 201


def test_bulk_bad_input_is_a_4xx_and_stores_nothing(api, lab_env):
    before = count_rows(lab_env)
    assert api.post("/api/v1/tasks/bulk", json=[{"title": "ok"}, {"title": "  "}]).status_code == 422
    assert api.post("/api/v1/tasks/bulk", json={"title": "not a list"}).status_code == 422
    assert bulk(api, 2, fail_after=0).status_code == 422
    assert bulk(api, 2, fail_after="abc").status_code == 422
    too_many = [{"title": "x"}] * 101
    assert api.post("/api/v1/tasks/bulk", json=too_many).status_code == 422
    assert count_rows(lab_env) == before
    assert bulk(api, 2, fail_after=5).status_code == 201  # never reached: nothing fails
    assert count_rows(lab_env) == before + 2


def test_updated_at_changes_on_update(api):
    task = create_task(api)
    assert task["updated_at"] == task["created_at"]
    time.sleep(0.05)
    put = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "Changed by PUT"}).json()
    assert put["created_at"] == task["created_at"]
    assert put["updated_at"] > task["created_at"]
    time.sleep(0.05)
    patch = api.patch(f"/api/v1/tasks/{task['id']}", json={"priority": "low"}).json()
    assert patch["updated_at"] > put["updated_at"]
    assert api.get(f"/api/v1/tasks/{task['id']}").json()["updated_at"] == patch["updated_at"]


def test_delete_then_get_404(api):
    task = create_task(api)
    assert api.delete(f"/api/v1/tasks/{task['id']}").status_code == 204
    assert api.get(f"/api/v1/tasks/{task['id']}").status_code == 404
    assert api.delete(f"/api/v1/tasks/{task['id']}").status_code == 404
    assert task["id"] not in [t["id"] for t in api.get("/api/v1/tasks").json()]


def test_unknown_id_is_404_and_bad_input_is_4xx(api):
    missing = 2_147_483_647
    assert api.put(f"/api/v1/tasks/{missing}", json={"title": "x"}).status_code == 404
    assert api.patch(f"/api/v1/tasks/{missing}", json={"title": "x"}).status_code == 404
    assert api.delete(f"/api/v1/tasks/{missing}").status_code == 404
    for task_id in ("0", "-1", "99999999999999999999", "abc"):
        for method in (api.put, api.patch):
            assert method(f"/api/v1/tasks/{task_id}", json={"title": "x"}).status_code == 422
        assert api.delete(f"/api/v1/tasks/{task_id}").status_code == 422
    task = create_task(api)
    for escaped in ("a\\u0000b", "a\\ud800b"):  # NUL and a lone surrogate, as raw JSON text
        raw = '{"title": "%s"}' % escaped
        for method in (api.put, api.patch):
            resp = method(f"/api/v1/tasks/{task['id']}", content=raw, headers={"content-type": "application/json"})
            assert resp.status_code == 422, (method, raw, resp.text)
    assert api.patch(f"/api/v1/tasks/{task['id']}", json={"colour": "red"}).status_code == 422
    assert api.get(f"/api/v1/tasks/{task['id']}").json()["title"] == "Check task"


def test_a_failed_request_leaves_no_trace_but_the_next_one_works(api):
    task = create_task(api)
    assert api.patch(f"/api/v1/tasks/{task['id']}", json={"title": "x" * 201}).status_code == 422
    assert api.get(f"/api/v1/tasks/{task['id']}").json() == task
    assert api.patch(f"/api/v1/tasks/{task['id']}", json={"title": "fine"}).json()["title"] == "fine"


def test_fail_after_is_ignored_outside_local():
    env = {**free_port_environment(), "ENVIRONMENT": "production"}
    with running_lab(LAB, env=env) as base_url:
        with httpx.Client(base_url=base_url, timeout=10, trust_env=False) as client:
            resp = bulk(client, 3, fail_after=2)
            assert resp.status_code == 201
            assert count_rows(env) == 3
