"""Lab 14: registration schedules a welcome e-mail and POST /tasks/exports builds a CSV in the background,
both with BackgroundTasks; the exports are owner-scoped and the e-mail goes to a file outbox."""

import csv
import io
import json
import re
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import httpx
import pytest

from harness import free_port_environment, running_lab
from helpers import auth_headers, problem, register

LAB = 14
TASKS = "/api/v1/tasks"
EXPORTS = "/api/v1/tasks/exports"
TYPE_CONFLICT = "https://taskapi.example/problems/conflict"
TYPE_NOT_FOUND = "https://taskapi.example/problems/not-found"
TYPE_RATE_LIMITED = "https://taskapi.example/problems/rate-limited"
EXPORT_KEYS = {"id", "status", "created_at", "download_url"}
HEADER = ["id", "title", "description", "status", "priority", "due_date", "completed_at", "created_at", "updated_at"]
WAIT_SECONDS = 10  # every wait below is a bounded loop, never a fixed sleep


@pytest.fixture(scope="module")
def lab_env(tmp_path_factory) -> dict[str, str]:
    """Limits too high to trip, and the outbox and the exports in folders the checks can read."""
    folder = tmp_path_factory.mktemp("lab14")
    return {
        **free_port_environment(),
        "RATE_LIMIT_LOGIN": "100000",
        "RATE_LIMIT_API": "100000",
        "OUTBOX_DIR": str(folder / "outbox"),
        "EXPORTS_DIR": str(folder / "exports"),
    }


def new_email() -> str:
    return f"user-{uuid.uuid4().hex[:12]}@example.com"


def new_user(api: httpx.Client) -> dict[str, str]:
    return auth_headers(api, register(api, new_email())["email"])


def add_task(api: httpx.Client, headers: dict[str, str], title: str, **fields) -> dict:
    resp = api.post(TASKS, json={"title": title, **fields}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def wait_for(condition: Callable[[], object], what: str, seconds: float = WAIT_SECONDS):
    """Poll until condition() is truthy and return its value; fail after `seconds`."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = condition()
        if value:
            return value
        time.sleep(0.2)
    raise AssertionError(f"timed out waiting for {what}")


def get_on_new_connection(api: httpx.Client, path: str, headers: dict[str, str]) -> httpx.Response:
    """uvicorn answers the next request on a connection only after the background function that
    followed the last one has finished, so a poll on the POST's connection would wait for the export."""
    with httpx.Client(base_url=api.base_url, timeout=10, trust_env=False) as fresh:
        return fresh.get(path, headers=headers)


def start_export(api: httpx.Client, headers: dict[str, str]) -> dict:
    resp = api.post(EXPORTS, headers={**headers, "Connection": "close"})
    assert resp.status_code == 202, resp.text
    return resp.json()


def wait_until_finished(api: httpx.Client, headers: dict[str, str], export_id: int) -> dict:
    """Poll the status endpoint until the export is done or failed."""

    def finished():
        resp = get_on_new_connection(api, f"{EXPORTS}/{export_id}", headers)
        assert resp.status_code == 200, resp.text
        return resp.json() if resp.json()["status"] in ("done", "failed") else None

    return wait_for(finished, f"export {export_id} to finish")


def export_rows(api: httpx.Client, headers: dict[str, str]) -> list[list[str]]:
    """Export the caller's tasks, wait for the file, and return the parsed CSV (header included)."""
    export = wait_until_finished(api, headers, start_export(api, headers)["id"])
    assert export["status"] == "done", export
    resp = api.get(export["download_url"], headers=headers)
    assert resp.status_code == 200, resp.text
    return list(csv.reader(io.StringIO(resp.content.decode("utf-8"), newline="")))


def outbox_messages(lab_env: dict[str, str], to: str) -> list[dict]:
    folder = Path(lab_env["OUTBOX_DIR"])
    if not folder.is_dir():
        return []
    messages = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]
    return [message for message in messages if message["to"] == to]


# --- the welcome e-mail ---------------------------------------------------------------------------


def test_register_returns_before_email_and_outbox_gets_one_file(api, lab_env):
    email = new_email()
    password = "Sup3r-Secret-Pass!"
    resp = api.post("/api/v1/auth/register", json={"email": email, "password": password, "full_name": "Wanda Welcome"})
    assert resp.status_code == 201, resp.text
    assert resp.json()["email"] == email
    messages = wait_for(lambda: outbox_messages(lab_env, email), "the welcome e-mail in the outbox")
    time.sleep(0.5)  # a second copy would have shown up by now
    assert len(outbox_messages(lab_env, email)) == 1
    message = messages[0]
    assert set(message) == {"to", "subject", "body", "sent_at"}
    assert message["subject"].strip() and "Wanda Welcome" in message["body"]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d.*(\+00:00|Z)", message["sent_at"]), message["sent_at"]
    raw = " ".join(path.read_text(encoding="utf-8") for path in Path(lab_env["OUTBOX_DIR"]).glob("*.json") if email in path.read_text(encoding="utf-8"))
    for secret in (password, "hashed_password", "$argon2", "access_token", "refresh_token"):
        assert secret not in raw


def test_a_failed_registration_sends_no_email(api, lab_env):
    email = new_email()
    register(api, email)
    wait_for(lambda: outbox_messages(lab_env, email), "the first welcome e-mail")
    again = api.post("/api/v1/auth/register", json={"email": email, "password": "Password123!", "full_name": "Twice"})
    assert again.status_code == 409, again.text
    bad = api.post("/api/v1/auth/register", json={"email": "not-an-address", "password": "Password123!", "full_name": "Bad"})
    assert bad.status_code == 422, bad.text
    time.sleep(1)
    assert len(outbox_messages(lab_env, email)) == 1  # only the account that was created got one
    assert outbox_messages(lab_env, "not-an-address") == []


def test_register_succeeds_when_email_sender_fails(tmp_path):
    blocker = tmp_path / "a-regular-file"
    blocker.write_text("not a folder", encoding="utf-8")
    env = {"OUTBOX_DIR": str(blocker / "outbox"), "RATE_LIMIT_LOGIN": "100000"}  # a folder cannot be made inside a file
    with running_lab(LAB, env=env) as base_url, httpx.Client(base_url=base_url, timeout=10, trust_env=False) as api:
        first = register(api, new_email())
        assert first["role"] == "user"
        time.sleep(1)  # the background function has run, and failed, by now
        second = register(api, new_email())
        assert second["id"] != first["id"]
        assert api.get("/api/v1/health").status_code == 200  # the server did not crash
        assert auth_headers(api, first["email"])["Authorization"].startswith("Bearer ")
        assert not (blocker / "outbox").exists()


# --- starting an export ---------------------------------------------------------------------------


def test_export_returns_202_with_location(api):
    headers = new_user(api)
    add_task(api, headers, "something to export")
    resp = api.post(EXPORTS, headers=headers)
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert set(body) == EXPORT_KEYS
    assert body["status"] == "pending" and body["download_url"] is None
    assert resp.headers["location"] == f"{EXPORTS}/{body['id']}"
    status = api.get(resp.headers["location"], headers=headers)
    assert status.status_code == 200, status.text
    assert set(status.json()) == EXPORT_KEYS and status.json()["id"] == body["id"]
    assert api.post(EXPORTS).status_code == 401  # a token is needed
    assert api.get(f"{EXPORTS}/{body['id']}").status_code == 401


def test_export_becomes_done_and_csv_has_header_plus_one_row_per_task(api):
    headers = new_user(api)
    made = [add_task(api, headers, f"Task {n}", status="done" if n % 2 else "todo", priority="high" if n % 3 == 0 else "low") for n in range(105)]
    export = wait_until_finished(api, headers, start_export(api, headers)["id"])
    assert export["status"] == "done"
    assert set(export) == EXPORT_KEYS
    assert export["download_url"] == f"{EXPORTS}/{export['id']}/download"
    resp = api.get(export["download_url"], headers=headers)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "text/csv; charset=utf-8"
    disposition = resp.headers["content-disposition"]
    assert disposition.startswith("attachment") and f"tasks-export-{export['id']}.csv" in disposition
    rows = list(csv.reader(io.StringIO(resp.text, newline="")))
    assert rows[0] == HEADER
    assert len(rows) == 1 + 105  # all of them, not one page of 20
    by_id = {int(row[0]): dict(zip(HEADER, row)) for row in rows[1:]}
    assert set(by_id) == {task["id"] for task in made}
    sample = made[3]
    assert by_id[sample["id"]]["title"] == "Task 3"
    assert by_id[sample["id"]]["status"] == "done" and by_id[sample["id"]]["priority"] == "high"
    assert by_id[sample["id"]]["description"] == "" and by_id[sample["id"]]["due_date"] == ""
    assert by_id[sample["id"]]["completed_at"] != ""  # a done task has a completion time
    assert by_id[made[0]["id"]]["completed_at"] == ""
    assert datetime.fromisoformat(by_id[sample["id"]]["created_at"]) == datetime.fromisoformat(sample["created_at"])
    assert [row[0] for row in rows[1:]] == [str(task["id"]) for task in made]  # oldest first


def test_export_of_a_user_without_tasks_is_just_the_header(api):
    assert export_rows(api, new_user(api)) == [HEADER]


def test_csv_cells_round_trip_and_formulas_are_neutralised(api):
    headers = new_user(api)
    for title in ("=1+1", "+SUM(A1)", "-2+3", "@cmd|calc", "plain, with \"quotes\"", "not = a formula"):
        add_task(api, headers, title, description="line one\nline two" if title.startswith("plain") else "=HYPERLINK(\"http://x\")")
    rows = export_rows(api, headers)
    titles = [row[1] for row in rows[1:]]
    assert titles == ["'=1+1", "'+SUM(A1)", "'-2+3", "'@cmd|calc", "plain, with \"quotes\"", "not = a formula"]
    descriptions = [row[2] for row in rows[1:]]
    assert descriptions[0] == "'=HYPERLINK(\"http://x\")"
    assert descriptions[4] == "line one\nline two"  # a comma, a quote or a line break is quoted, not changed


def test_files_are_named_by_export_id_only(api, lab_env):
    headers = new_user(api)
    add_task(api, headers, "../../evil.csv")
    export = wait_until_finished(api, headers, start_export(api, headers)["id"])
    names = {path.name for path in Path(lab_env["EXPORTS_DIR"]).iterdir()}
    assert names and all(re.fullmatch(r"[A-Za-z0-9_.-]*\d+\.csv", name) for name in names), names
    assert any(re.search(rf"(?<!\d){export['id']}\.csv$", name) for name in names)
    assert not (Path(lab_env["EXPORTS_DIR"]).parent / "evil.csv").exists()


# --- download rules and ownership -----------------------------------------------------------------


@pytest.fixture(scope="module")
def slow_api(tmp_path_factory):
    """A lab whose exports take two seconds, so a check can look at one while it is not done."""
    env = {"EXPORT_DELAY_SECONDS": "2", "RATE_LIMIT_API": "100000", "RATE_LIMIT_LOGIN": "100000"}
    with running_lab(LAB, env=env) as base_url:
        with httpx.Client(base_url=base_url, timeout=10, trust_env=False) as client:
            yield client


def test_download_before_done_is_409(slow_api):
    headers = new_user(slow_api)
    add_task(slow_api, headers, "slow one")
    export = start_export(slow_api, headers)
    early = get_on_new_connection(slow_api, f"{EXPORTS}/{export['id']}/download", headers)
    body = problem(early)
    assert early.status_code == 409, early.text
    assert body["type"] == TYPE_CONFLICT and body["status"] == 409
    assert body["instance"] == f"{EXPORTS}/{export['id']}/download"
    status = get_on_new_connection(slow_api, f"{EXPORTS}/{export['id']}", headers).json()
    assert status["status"] in ("pending", "running") and status["download_url"] is None
    finished = wait_until_finished(slow_api, headers, export["id"])
    assert finished["status"] == "done"
    assert slow_api.get(finished["download_url"], headers=headers).status_code == 200


def test_status_goes_through_running_before_done(slow_api):
    headers = new_user(slow_api)
    export = start_export(slow_api, headers)
    seen = [export["status"]]

    def poll():
        seen.append(get_on_new_connection(slow_api, f"{EXPORTS}/{export['id']}", headers).json()["status"])
        return seen[-1] == "done"

    wait_for(poll, "the export to be done")
    assert "running" in seen and set(seen) <= {"pending", "running", "done"}, seen


def test_other_users_export_is_404(api):
    alice, bob = new_user(api), new_user(api)
    add_task(api, alice, "Alice's secret plan")
    export = wait_until_finished(api, alice, start_export(api, alice)["id"])
    assert export["status"] == "done"
    for path in (f"{EXPORTS}/{export['id']}", f"{EXPORTS}/{export['id']}/download"):
        resp = api.get(path, headers=bob)
        body = problem(resp)
        assert resp.status_code == 404, (path, resp.text)
        assert body["type"] == TYPE_NOT_FOUND
        assert "Alice" not in resp.text
        assert api.get(path, headers=alice).status_code == 200  # Alice still sees her own
    missing = api.get(f"{EXPORTS}/2147483647", headers=bob)
    assert problem(missing)["type"] == TYPE_NOT_FOUND  # an id that never existed looks the same
    for bad in ("0", "abc", "99999999999999999999", "-1"):
        resp = api.get(f"{EXPORTS}/{bad}", headers=bob)
        assert resp.status_code == 422, (bad, resp.text)  # bad input is a 4xx, never a 500


def test_csv_contains_only_callers_tasks(api):
    alice, bob = new_user(api), new_user(api)
    for n in range(3):
        add_task(api, alice, f"Alice {n}")
    for n in range(2):
        add_task(api, bob, f"Bob {n}")
    alice_rows, bob_rows = export_rows(api, alice), export_rows(api, bob)
    assert [row[1] for row in alice_rows[1:]] == ["Alice 0", "Alice 1", "Alice 2"]
    assert [row[1] for row in bob_rows[1:]] == ["Bob 0", "Bob 1"]


def test_export_routes_work_and_are_registered_before_task_id_and_bare_exports_is_422(api):
    """The working export routes are not taken for task routes, and the routes are registered literal-first.
    GET /tasks/exports (no id, not in the contract) is still a 422 from path.task_id: the order changes nothing there."""
    headers = new_user(api)
    export = start_export(api, headers)  # POST /tasks/exports is the export, not a task
    resp = api.get(f"{EXPORTS}/{export['id']}", headers=headers)
    assert resp.status_code == 200 and resp.json()["id"] == export["id"]
    assert "path.task_id" not in api.get(f"{EXPORTS}/{export['id']}/download", headers=headers).text
    paths = list(api.get("/openapi.json").json()["paths"])
    assert paths.index(EXPORTS) < paths.index(f"{TASKS}/{{task_id}}")  # registered first
    assert paths.index(f"{EXPORTS}/{{export_id}}") < paths.index(f"{TASKS}/{{task_id}}")
    assert api.get(f"{TASKS}/{export['id']}", headers=headers).status_code == 404  # a task id is still a task id
    bare = api.get(EXPORTS, headers=headers)  # documented behaviour: no such route, so "exports" is read as a task id
    assert bare.status_code == 422, bare.text
    assert [error["field"] for error in problem(bare)["errors"]] == ["path.task_id"]


def test_openapi_documents_the_exports(api):
    spec = api.get("/openapi.json").json()
    create = spec["paths"][EXPORTS]["post"]
    assert "202" in create["responses"]
    assert create["responses"]["202"]["content"]["application/json"]["schema"] == {"$ref": "#/components/schemas/ExportRead"}
    read = spec["components"]["schemas"]["ExportRead"]
    assert set(read["properties"]) == EXPORT_KEYS
    assert set(spec["paths"][f"{EXPORTS}/{{export_id}}"]) == {"get"}
    assert set(spec["paths"][f"{EXPORTS}/{{export_id}}/download"]) == {"get"}


# --- a failure in the background ------------------------------------------------------------------


def test_a_failing_export_is_marked_failed_and_the_server_keeps_running(tmp_path):
    blocker = tmp_path / "a-regular-file"
    blocker.write_text("not a folder", encoding="utf-8")
    env = {"EXPORTS_DIR": str(blocker / "exports"), "RATE_LIMIT_API": "100000", "RATE_LIMIT_LOGIN": "100000"}
    with running_lab(LAB, env=env) as base_url, httpx.Client(base_url=base_url, timeout=10, trust_env=False) as api:
        headers = new_user(api)
        add_task(api, headers, "will not be exported")
        export = wait_until_finished(api, headers, start_export(api, headers)["id"])
        assert export["status"] == "failed" and export["download_url"] is None
        resp = api.get(f"{EXPORTS}/{export['id']}/download", headers=headers)
        body = problem(resp)
        assert resp.status_code == 409, resp.text
        assert body["type"] == TYPE_CONFLICT and "failed" in body["detail"].lower()
        assert str(tmp_path) not in resp.text  # no server paths in the answer
        assert api.get("/api/v1/health").status_code == 200  # the server survived
        again = wait_until_finished(api, headers, start_export(api, headers)["id"])
        assert again["status"] == "failed" and again["id"] != export["id"]
        assert api.get(TASKS, headers=headers).status_code == 200


# --- the rate limit -------------------------------------------------------------------------------


def test_export_routes_share_the_per_user_api_limit():
    env = {"RATE_LIMIT_API": "3", "RATE_LIMIT_WINDOW_SECONDS": "30", "RATE_LIMIT_LOGIN": "100000"}
    with running_lab(LAB, env=env) as base_url, httpx.Client(base_url=base_url, timeout=10, trust_env=False) as api:
        headers = new_user(api)
        first = api.post(EXPORTS, headers=headers)
        assert (first.status_code, first.headers["x-ratelimit-limit"], first.headers["x-ratelimit-remaining"]) == (202, "3", "2")
        assert api.get(f"{EXPORTS}/{first.json()['id']}", headers=headers).headers["x-ratelimit-remaining"] == "1"
        assert api.get(TASKS, headers=headers).headers["x-ratelimit-remaining"] == "0"  # the same counter
        blocked = api.post(EXPORTS, headers=headers)
        assert blocked.status_code == 429, blocked.text
        assert problem(blocked)["type"] == TYPE_RATE_LIMITED and "retry-after" in blocked.headers
