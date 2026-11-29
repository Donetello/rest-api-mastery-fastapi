"""Lab 5: request handling and async: in-memory task CRUD, a dependency, and the async stopwatch demo."""

import asyncio
import time

import httpx

LAB = 5
CONCURRENT_CALLS = 5


def create_task(api: httpx.Client, **fields) -> dict:
    """Each check makes its own task, so no check depends on another's rows."""
    resp = api.post("/api/v1/tasks", json={"title": "Check task", **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()


def seconds_for_concurrent_slow_calls(api: httpx.Client, mode: str) -> float:
    """Fire five requests at once at the demo route and return how long all of them took."""

    async def fire() -> float:
        async with httpx.AsyncClient(base_url=str(api.base_url), timeout=30, trust_env=False) as client:
            started = time.perf_counter()
            responses = await asyncio.gather(
                *(client.get("/api/v1/demo/slow", params={"mode": mode}) for _ in range(CONCURRENT_CALLS))
            )
            elapsed = time.perf_counter() - started
        assert [r.status_code for r in responses] == [200] * CONCURRENT_CALLS
        return elapsed

    return asyncio.run(fire())


def test_create_returns_201_and_location(api):
    resp = api.post("/api/v1/tasks", json={"title": "Write the lab", "priority": "high"})
    assert resp.status_code == 201
    task = resp.json()
    assert resp.headers["location"] == f"/api/v1/tasks/{task['id']}"
    assert task["title"] == "Write the lab"
    assert task["priority"] == "high"
    assert task["status"] == "todo"
    assert task["created_at"].endswith("Z") and task["updated_at"].endswith("Z")
    assert "source" not in task
    assert api.get(resp.headers["location"]).json() == task


def test_source_header_is_stored_only_when_sent(api):
    resp = api.post("/api/v1/tasks", json={"title": "Via CLI"}, headers={"X-Request-Source": "cli"})
    assert resp.json()["source"] == "cli"


def test_ids_are_never_reused(api):
    first = create_task(api)
    assert api.delete(f"/api/v1/tasks/{first['id']}").status_code == 204
    assert create_task(api)["id"] > first["id"]


def test_get_unknown_task_returns_404(api):
    assert api.get("/api/v1/tasks/999999").status_code == 404


def test_delete_returns_204(api):
    task = create_task(api)
    resp = api.delete(f"/api/v1/tasks/{task['id']}")
    assert resp.status_code == 204
    assert resp.content == b""
    assert api.get(f"/api/v1/tasks/{task['id']}").status_code == 404
    assert api.delete(f"/api/v1/tasks/{task['id']}").status_code == 404


def test_put_replaces_and_unknown_id_is_404(api):
    task = create_task(api, priority="high", description="old")
    resp = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "New title", "status": "done"})
    assert resp.status_code == 200
    replaced = resp.json()
    assert replaced["id"] == task["id"]
    assert replaced["created_at"] == task["created_at"]
    assert replaced["title"] == "New title"
    assert replaced["status"] == "done"
    assert replaced["priority"] == "medium"
    assert replaced["description"] is None
    assert api.put("/api/v1/tasks/999999", json={"title": "Nobody"}).status_code == 404


def test_status_query_filters(api):
    todo = create_task(api, status="todo")
    done = create_task(api, status="done")
    done_ids = [t["id"] for t in api.get("/api/v1/tasks", params={"status": "done"}).json()]
    assert done["id"] in done_ids
    assert todo["id"] not in done_ids
    all_ids = [t["id"] for t in api.get("/api/v1/tasks").json()]
    assert todo["id"] in all_ids and done["id"] in all_ids


def test_path_param_must_be_int(api):
    assert api.get("/api/v1/tasks/abc").status_code == 422


def test_bad_bodies_give_4xx(api):
    assert api.post("/api/v1/tasks", json={"description": "no title"}).status_code == 422
    assert api.post("/api/v1/tasks", json=["not", "an", "object"]).status_code == 422
    assert api.post("/api/v1/tasks", content=b"{broken", headers={"content-type": "application/json"}
                    ).status_code == 422


def test_numeric_title_is_accepted_until_lesson_6(api):
    resp = api.post("/api/v1/tasks", json={"title": 12345})
    assert resp.status_code == 201
    assert resp.json()["title"] == 12345


def test_demo_route_is_hidden_from_the_docs(api):
    paths = api.get("/openapi.json").json()["paths"]
    assert "/api/v1/tasks/{task_id}" in paths
    assert not any("demo" in path for path in paths)


def test_demo_modes_all_answer_and_unknown_mode_is_422(api):
    for mode in ("sync", "async", "blocking"):
        resp = api.get("/api/v1/demo/slow", params={"mode": mode})
        assert resp.status_code == 200
        assert resp.json()["mode"] == mode
    assert api.get("/api/v1/demo/slow", params={"mode": "fast"}).status_code == 422


def test_async_sleep_does_not_block_other_requests(api):
    assert seconds_for_concurrent_slow_calls(api, "async") < 2.5


def test_sync_route_runs_in_the_thread_pool(api):
    assert seconds_for_concurrent_slow_calls(api, "sync") < 2.5


def test_blocking_sleep_in_async_route_serialises(api):
    assert seconds_for_concurrent_slow_calls(api, "blocking") > 4
