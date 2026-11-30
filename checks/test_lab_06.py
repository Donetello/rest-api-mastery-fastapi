"""Lab 6: Pydantic validation and serialisation: schemas for create, replace, patch and read."""

from datetime import UTC, date, datetime, timedelta

import httpx

LAB = 6
TASKREAD_FIELDS = {"id", "title", "description", "status", "priority", "due_date", "created_at", "updated_at"}
# owner_id and completed_at are in the lab 3 contract too; they arrive with lab 9.


def create_task(api: httpx.Client, **fields) -> dict:
    """Each check makes its own task, so no check depends on another's rows."""
    resp = api.post("/api/v1/tasks", json={"title": "Check task", **fields})
    assert resp.status_code == 201, resp.text
    return resp.json()


def assert_rejected_on(resp: httpx.Response, field: str) -> None:
    """Validation failures keep FastAPI's default 422 body here: check the status and the field name."""
    assert resp.status_code == 422, resp.text
    assert field in resp.text


def utc_today() -> date:
    return datetime.now(UTC).date()


def test_blank_title_rejected_422(api):
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": "   "}), "title")
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": ""}), "title")


def test_title_over_200_rejected(api):
    assert api.post("/api/v1/tasks", json={"title": "x" * 200}).status_code == 201
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": "x" * 201}), "title")


def test_title_must_be_a_string(api):
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": 12345}), "title")


def test_missing_title_rejected(api):
    assert_rejected_on(api.post("/api/v1/tasks", json={"description": "no title"}), "title")


def test_unknown_status_rejected(api):
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": "t", "status": "banana"}), "status")
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": "t", "priority": "urgent"}), "priority")
    assert_rejected_on(api.get("/api/v1/tasks", params={"status": "banana"}), "status")


def test_description_over_2000_rejected(api):
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": "t", "description": "d" * 2001}), "description")


def test_bad_due_date_rejected(api):
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": "t", "due_date": "next friday"}), "due_date")


def test_past_due_date_rejected_on_create(api):
    yesterday = (utc_today() - timedelta(days=1)).isoformat()
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": "t", "due_date": yesterday}), "due_date")


def test_past_due_date_rejected_on_replace(api):
    task = create_task(api)
    yesterday = (utc_today() - timedelta(days=1)).isoformat()
    resp = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "t", "due_date": yesterday})
    assert_rejected_on(resp, "due_date")


def test_today_and_future_due_dates_are_accepted(api):
    today = utc_today()
    assert create_task(api, due_date=today.isoformat())["due_date"] == today.isoformat()
    tomorrow = (today + timedelta(days=1)).isoformat()
    assert create_task(api, due_date=tomorrow)["due_date"] == tomorrow


def test_extra_field_rejected(api):
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": "t", "color": "red"}), "color")
    assert_rejected_on(api.post("/api/v1/tasks", json={"title": "t", "id": 99}), "id")
    task = create_task(api)
    assert_rejected_on(api.put(f"/api/v1/tasks/{task['id']}", json={"title": "t", "color": "red"}), "color")
    assert_rejected_on(api.patch(f"/api/v1/tasks/{task['id']}", json={"color": "red"}), "color")


def test_title_is_stripped(api):
    task = create_task(api, title="  Write the lab \t")
    assert task["title"] == "Write the lab"
    replaced = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "  New  "}).json()
    assert replaced["title"] == "New"
    patched = api.patch(f"/api/v1/tasks/{task['id']}", json={"title": "  Newer "}).json()
    assert patched["title"] == "Newer"


def test_defaults_come_from_the_schema(api):
    task = create_task(api)
    assert (task["status"], task["priority"]) == ("todo", "medium")
    assert (task["description"], task["due_date"]) == (None, None)


def test_response_matches_taskread_fields(api):
    created = create_task(api, description="d", due_date=utc_today().isoformat())
    assert set(created) == TASKREAD_FIELDS
    assert set(api.get(f"/api/v1/tasks/{created['id']}").json()) == TASKREAD_FIELDS
    listed = api.get("/api/v1/tasks").json()
    assert listed and all(set(task) == TASKREAD_FIELDS for task in listed)
    replaced = api.put(f"/api/v1/tasks/{created['id']}", json={"title": "again"}).json()
    assert set(replaced) == TASKREAD_FIELDS
    patched = api.patch(f"/api/v1/tasks/{created['id']}", json={"priority": "low"}).json()
    assert set(patched) == TASKREAD_FIELDS


def test_openapi_documents_the_contract_schemas(api):
    schemas = api.get("/openapi.json").json()["components"]["schemas"]
    for name in ("TaskCreate", "TaskReplace", "TaskUpdate", "TaskRead", "TaskStatus", "TaskPriority"):
        assert name in schemas, name
    assert set(schemas["TaskRead"]["properties"]) == TASKREAD_FIELDS
    assert schemas["TaskStatus"]["enum"] == ["todo", "in_progress", "done"]
    assert schemas["TaskPriority"]["enum"] == ["low", "medium", "high"]
    assert schemas["TaskCreate"]["required"] == ["title"]
    assert "required" not in schemas["TaskUpdate"]


def test_patch_changes_only_sent_fields(api):
    due = (utc_today() + timedelta(days=3)).isoformat()
    task = create_task(api, description="keep me", status="in_progress", priority="high", due_date=due)
    resp = api.patch(f"/api/v1/tasks/{task['id']}", json={"title": "Renamed"})
    assert resp.status_code == 200
    patched = resp.json()
    assert patched["title"] == "Renamed"
    untouched = ("description", "status", "priority", "due_date", "created_at")
    assert {k: patched[k] for k in untouched} == {k: task[k] for k in untouched}
    assert api.get(f"/api/v1/tasks/{task['id']}").json() == patched
    assert api.patch(f"/api/v1/tasks/{task['id']}", json={}).json()["title"] == "Renamed"


def test_patch_can_set_description_to_null(api):
    due = (utc_today() + timedelta(days=1)).isoformat()
    task = create_task(api, description="remove me", due_date=due)
    resp = api.patch(f"/api/v1/tasks/{task['id']}", json={"description": None, "due_date": None})
    assert resp.status_code == 200
    assert resp.json()["description"] is None
    assert resp.json()["due_date"] is None
    assert api.get(f"/api/v1/tasks/{task['id']}").json()["description"] is None


def test_patch_null_title_status_or_priority_is_422(api):
    task = create_task(api)
    for field in ("title", "status", "priority"):
        assert_rejected_on(api.patch(f"/api/v1/tasks/{task['id']}", json={field: None}), field)
    assert api.get(f"/api/v1/tasks/{task['id']}").json()["title"] == "Check task"


def test_patch_validates_values_and_unknown_id(api):
    task = create_task(api)
    assert_rejected_on(api.patch(f"/api/v1/tasks/{task['id']}", json={"title": "  "}), "title")
    assert_rejected_on(api.patch(f"/api/v1/tasks/{task['id']}", json={"status": "banana"}), "status")
    assert api.patch("/api/v1/tasks/999999", json={"title": "Nobody"}).status_code == 404


def test_create_returns_201_and_location(api):
    resp = api.post("/api/v1/tasks", json={"title": "Write the lab", "priority": "high"})
    assert resp.status_code == 201
    task = resp.json()
    assert resp.headers["location"] == f"/api/v1/tasks/{task['id']}"
    assert task["priority"] == "high"
    assert task["created_at"].endswith("Z") and task["updated_at"].endswith("Z")
    assert api.get(resp.headers["location"]).json() == task


def test_source_header_is_gone(api):
    resp = api.post("/api/v1/tasks", json={"title": "Via CLI"}, headers={"X-Request-Source": "cli"})
    assert resp.status_code == 201
    assert "source" not in resp.json()


def test_put_replaces_and_unknown_id_is_404(api):
    task = create_task(api, priority="high", description="old")
    resp = api.put(f"/api/v1/tasks/{task['id']}", json={"title": "New title", "status": "done"})
    assert resp.status_code == 200
    replaced = resp.json()
    assert (replaced["id"], replaced["created_at"]) == (task["id"], task["created_at"])
    assert (replaced["status"], replaced["priority"], replaced["description"]) == ("done", "medium", None)
    assert_rejected_on(api.put(f"/api/v1/tasks/{task['id']}", json={"status": "done"}), "title")
    assert api.put("/api/v1/tasks/999999", json={"title": "Nobody"}).status_code == 404


def test_delete_and_ids_are_never_reused(api):
    first = create_task(api)
    resp = api.delete(f"/api/v1/tasks/{first['id']}")
    assert resp.status_code == 204 and resp.content == b""
    assert api.get(f"/api/v1/tasks/{first['id']}").status_code == 404
    assert api.delete(f"/api/v1/tasks/{first['id']}").status_code == 404
    assert create_task(api)["id"] > first["id"]


def test_status_query_filters(api):
    todo = create_task(api, status="todo")
    done = create_task(api, status="done")
    done_ids = [t["id"] for t in api.get("/api/v1/tasks", params={"status": "done"}).json()]
    assert done["id"] in done_ids and todo["id"] not in done_ids


def test_bad_requests_give_4xx(api):
    assert api.get("/api/v1/tasks/abc").status_code == 422
    assert api.get("/api/v1/tasks/999999").status_code == 404
    assert api.post("/api/v1/tasks", json=["not", "an", "object"]).status_code == 422
    resp = api.post("/api/v1/tasks", content=b"{broken", headers={"content-type": "application/json"})
    assert resp.status_code == 422


def test_demo_routes_still_answer_and_stay_hidden(api):
    for mode in ("sync", "async", "blocking"):
        assert api.get(f"/api/v1/demo/slow/{mode}").json()["mode"] == mode
    assert not any("demo" in path for path in api.get("/openapi.json").json()["paths"])
