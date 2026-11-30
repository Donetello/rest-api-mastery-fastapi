"""Lab 13: GET /tasks is a page (limit, offset, filters, sort, total) and the API rate limits login and
the task routes: 429 problem documents with Retry-After, and X-RateLimit-* headers on limited routes."""

import asyncio
import time
import uuid
from datetime import UTC, datetime, timedelta

import asyncpg
import httpx
import pytest

from harness import free_port_environment, lab_dir, load_check_config, run_in_lab, running_lab
from helpers import auth_headers, problem, register

LAB = 13
TYPE_RATE_LIMITED = "https://taskapi.example/problems/rate-limited"
TYPE_VALIDATION = "https://taskapi.example/problems/validation-error"
TASKS = "/api/v1/tasks"
SORT_VALUES = [f"{prefix}{name}" for name in ("created_at", "due_date", "priority", "title") for prefix in ("", "-")]
PAGE_KEYS = {"items", "total", "limit", "offset"}


@pytest.fixture(scope="module")
def lab_env() -> dict[str, str]:
    """Most checks sign in and list a lot: their lab runs with limits too high to trip."""
    return {**free_port_environment(), "RATE_LIMIT_LOGIN": "100000", "RATE_LIMIT_API": "100000"}


def new_email() -> str:
    return f"user-{uuid.uuid4().hex[:12]}@example.com"


def new_user(api: httpx.Client) -> dict[str, str]:
    """Register a user, log in, and return its Authorization header."""
    return auth_headers(api, register(api, new_email())["email"])


def add_task(api: httpx.Client, headers: dict[str, str], title: str, **fields) -> dict:
    resp = api.post(TASKS, json={"title": title, **fields}, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def get_page(api: httpx.Client, headers: dict[str, str], **params) -> dict:
    resp = api.get(TASKS, params=params, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def titles(page: dict) -> list[str]:
    return [item["title"] for item in page["items"]]


def in_days(days: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=days)).isoformat()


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


# --- pagination ---------------------------------------------------------------------------------


def test_default_page_is_20_newest_first(api):
    headers = new_user(api)
    ids = [add_task(api, headers, f"Task {n}")["id"] for n in range(25)]
    page = get_page(api, headers)
    assert set(page) == PAGE_KEYS
    assert (page["total"], page["limit"], page["offset"]) == (25, 20, 0)
    assert [item["id"] for item in page["items"]] == sorted(ids, reverse=True)[:20]
    created = [item["created_at"] for item in page["items"]]
    assert created == sorted(created, reverse=True)
    assert {"id", "title", "owner_id", "created_at"} <= set(page["items"][0])  # still TaskRead items


def test_empty_list_is_an_empty_page(api):
    page = get_page(api, new_user(api))
    assert page == {"items": [], "total": 0, "limit": 20, "offset": 0}


def test_limit_and_offset_walk_all_items_without_duplicates(api):
    headers = new_user(api)
    created = {add_task(api, headers, f"Task {n}")["id"] for n in range(45)}
    seen: list[int] = []
    for offset in range(0, 60, 7):
        page = get_page(api, headers, limit=7, offset=offset)
        assert (page["limit"], page["offset"], page["total"]) == (7, offset, 45)
        assert len(page["items"]) == min(7, max(0, 45 - offset))
        seen += [item["id"] for item in page["items"]]
    assert len(seen) == len(set(seen)) == 45
    assert set(seen) == created
    assert seen == sorted(seen, reverse=True)  # the pages join up in the sort order


def test_total_ignores_limit(api):
    alice, bob = new_user(api), new_user(api)
    for n in range(12):
        add_task(api, alice, f"Alice {n}", status="done" if n < 4 else "todo")
    add_task(api, bob, "Bob's, never counted for Alice")
    page = get_page(api, alice, limit=5, offset=10)
    assert (page["total"], len(page["items"])) == (12, 2)
    beyond = get_page(api, alice, limit=5, offset=100)
    assert (beyond["total"], beyond["items"]) == (12, [])
    assert get_page(api, alice, limit=1)["total"] == 12
    filtered = get_page(api, alice, limit=1, status="done")
    assert (filtered["total"], len(filtered["items"])) == (4, 1)  # the count follows the filters


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"limit": -5},
        {"limit": "ten"},
        {"offset": -1},
        {"offset": "1.5"},
        {"offset": 10**30},  # would overflow the database's integer: a 422, never a 500
    ],
)
def test_limit_0_101_and_negative_offset_are_422(api, params):
    headers = new_user(api)
    resp = api.get(TASKS, params=params, headers=headers)
    body = problem(resp)
    assert resp.status_code == 422, resp.text
    assert body["type"] == TYPE_VALIDATION
    assert [error["field"] for error in body["errors"]] == [f"query.{next(iter(params))}"]
    assert get_page(api, headers, limit=100)["limit"] == 100  # 100 is the largest allowed page


def test_unknown_query_parameter_is_422(api):
    headers = new_user(api)
    for name in ("page", "owner_id", "q"):
        resp = api.get(TASKS, params={name: "1"}, headers=headers)
        assert resp.status_code == 422, (name, resp.text)
        assert [error["field"] for error in problem(resp)["errors"]] == [f"query.{name}"]


# --- filters ------------------------------------------------------------------------------------


def test_filter_by_status_and_priority_combined(api):
    headers = new_user(api)
    add_task(api, headers, "todo high 1", status="todo", priority="high")
    add_task(api, headers, "todo low", status="todo", priority="low")
    add_task(api, headers, "done high", status="done", priority="high")
    add_task(api, headers, "doing high", status="in_progress", priority="high")
    add_task(api, headers, "todo high 2", status="todo", priority="high")
    both = get_page(api, headers, status="todo", priority="high", sort="title")
    assert titles(both) == ["todo high 1", "todo high 2"]
    assert both["total"] == 2
    assert get_page(api, headers, status="todo")["total"] == 3
    assert get_page(api, headers, priority="high")["total"] == 4
    assert get_page(api, headers, status="done", priority="low")["items"] == []
    for params in ({"status": "bogus"}, {"priority": "urgent"}, {"status": "DONE"}):
        assert api.get(TASKS, params=params, headers=headers).status_code == 422, params


def test_filters_only_ever_see_the_callers_tasks(api):
    alice, bob = new_user(api), new_user(api)
    add_task(api, alice, "Alice's", status="done", priority="high", due_date=in_days(3))
    add_task(api, bob, "Bob's", status="done", priority="high", due_date=in_days(3))
    page = get_page(api, alice, status="done", priority="high", due_before=in_days(10), due_after=in_days(0))
    assert titles(page) == ["Alice's"]
    assert page["total"] == 1


def test_due_before_and_after(api):
    headers = new_user(api)
    for title, days in (("in 1", 1), ("in 5", 5), ("in 10", 10)):
        add_task(api, headers, title, due_date=in_days(days))
    add_task(api, headers, "no due date")

    def found(**params) -> set[str]:
        page = get_page(api, headers, **params)
        assert page["total"] == len(page["items"])
        return set(titles(page))

    assert found(due_before=in_days(5)) == {"in 1", "in 5"}  # inclusive; no due date never matches
    assert found(due_after=in_days(5)) == {"in 5", "in 10"}  # inclusive too
    assert found(due_after=in_days(1), due_before=in_days(10)) == {"in 1", "in 5", "in 10"}
    assert found(due_after=in_days(5), due_before=in_days(5)) == {"in 5"}
    assert found(due_after=in_days(6), due_before=in_days(4)) == set()
    assert found(due_before=in_days(0)) == set()
    assert found() == {"in 1", "in 5", "in 10", "no due date"}
    for bad in ("tomorrow", "2026-13-40", "2026-02-30", ""):
        assert api.get(TASKS, params={"due_before": bad}, headers=headers).status_code == 422, bad


# --- sorting ------------------------------------------------------------------------------------


def test_sort_by_priority_is_semantic(api):
    headers = new_user(api)  # alphabetical order would be high, low, medium: the check would fail
    add_task(api, headers, "a", priority="high")
    add_task(api, headers, "b", priority="low")
    add_task(api, headers, "c", priority="medium")
    add_task(api, headers, "d", priority="low")
    add_task(api, headers, "e", priority="high")
    page = get_page(api, headers, sort="priority")
    assert [item["priority"] for item in page["items"]] == ["low", "low", "medium", "high", "high"]
    assert titles(page) == ["b", "d", "c", "a", "e"]  # ties by id, oldest first


def test_descending_sort_prefix(api):
    headers = new_user(api)
    add_task(api, headers, "charlie", priority="low", due_date=in_days(2))
    add_task(api, headers, "alpha", priority="high", due_date=in_days(9))
    add_task(api, headers, "bravo", priority="low")
    add_task(api, headers, "delta", priority="medium", due_date=in_days(5))
    assert titles(get_page(api, headers, sort="title")) == ["alpha", "bravo", "charlie", "delta"]
    assert titles(get_page(api, headers, sort="-title")) == ["delta", "charlie", "bravo", "alpha"]
    assert titles(get_page(api, headers, sort="created_at")) == ["charlie", "alpha", "bravo", "delta"]
    assert titles(get_page(api, headers, sort="-created_at")) == ["delta", "bravo", "alpha", "charlie"]
    assert titles(get_page(api, headers, sort="priority")) == ["charlie", "bravo", "delta", "alpha"]
    # "-" reverses everything, ties included.
    assert titles(get_page(api, headers, sort="-priority")) == ["alpha", "delta", "bravo", "charlie"]
    # No due date sorts last in both directions.
    assert titles(get_page(api, headers, sort="due_date")) == ["charlie", "delta", "alpha", "bravo"]
    assert titles(get_page(api, headers, sort="-due_date")) == ["alpha", "delta", "charlie", "bravo"]


def test_sort_is_stable_across_pages_when_values_tie(api):
    headers = new_user(api)
    for n in range(12):
        add_task(api, headers, f"same {n}", priority="medium")  # every row ties on priority
    for sort in ("priority", "-priority"):
        walked = [
            item["id"] for offset in range(0, 12, 5) for item in get_page(api, headers, sort=sort, limit=5, offset=offset)["items"]
        ]
        assert len(walked) == len(set(walked)) == 12, sort


@pytest.mark.parametrize("sort", ["bogus", "owner_id", "id", "-id", "status", "CREATED_AT", "--title", "title desc", ""])
def test_unknown_sort_field_422_not_500(api, sort):
    resp = api.get(TASKS, params={"sort": sort}, headers=new_user(api))
    body = problem(resp)
    assert resp.status_code == 422, resp.text
    assert [error["field"] for error in body["errors"]] == ["query.sort"]


@pytest.mark.parametrize(
    "sort",
    [
        "title; DROP TABLE tasks; --",
        "title, (SELECT pg_sleep(5))",
        "(CASE WHEN (1=1) THEN title ELSE description END)",
        "title' OR '1'='1",
        "1",
        "created_at,id",
        "-title\x00",
    ],
)
def test_sql_injection_in_sort_is_422(api, sort):
    headers = new_user(api)
    add_task(api, headers, "still here")
    started = time.monotonic()
    resp = api.get(TASKS, params={"sort": sort}, headers=headers)
    assert resp.status_code == 422, resp.text
    assert problem(resp)["type"] == TYPE_VALIDATION
    assert time.monotonic() - started < 4  # pg_sleep(5) never ran
    assert titles(get_page(api, headers)) == ["still here"]  # the table is still there


def test_openapi_documents_the_page_and_the_allowed_sort_values(api):
    spec = api.get("/openapi.json").json()
    operation = spec["paths"][f"{TASKS}"]["get"]
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert schema == {"$ref": "#/components/schemas/TaskPage"}
    assert set(spec["components"]["schemas"]["TaskPage"]["properties"]) == PAGE_KEYS
    parameters = {parameter["name"]: parameter["schema"] for parameter in operation["parameters"]}
    assert set(parameters) == {"limit", "offset", "status", "priority", "due_before", "due_after", "sort"}
    assert (parameters["limit"]["minimum"], parameters["limit"]["maximum"], parameters["limit"]["default"]) == (1, 100, 20)
    assert parameters["offset"]["minimum"] == 0
    assert sorted(parameters["sort"]["enum"]) == sorted(SORT_VALUES)
    assert parameters["sort"]["default"] == "-created_at"


def test_indexes_for_the_new_queries_exist(api, lab_env):
    definitions = " ".join(row["indexdef"] for row in sql(lab_env, "SELECT indexdef FROM pg_indexes WHERE tablename = 'tasks'"))
    assert "(owner_id, status)" in definitions
    assert "(owner_id, due_date)" in definitions


# --- rate limiting: login -----------------------------------------------------------------------


def test_sixth_login_in_a_minute_is_429_with_retry_after():
    with running_lab(LAB) as base_url, httpx.Client(base_url=base_url, timeout=10, trust_env=False) as api:
        email = register(api, new_email())["email"]
        login = {"username": email, "password": "Password123!"}
        wrong = {"username": email, "password": "Not-the-password-1"}
        # The first five attempts count, whether or not they succeed.
        statuses = [api.post("/api/v1/auth/login", data=form).status_code for form in (wrong, wrong, login, wrong, login)]
        assert statuses == [401, 401, 200, 401, 200]
        sixth = api.post("/api/v1/auth/login", data=login)  # the right password does not help now
        body = problem(sixth)
        assert sixth.status_code == 429, sixth.text
        assert (body["type"], body["title"], body["status"]) == (TYPE_RATE_LIMITED, "Too Many Requests", 429)
        assert body["instance"] == "/api/v1/auth/login"
        assert sixth.headers["retry-after"].isdigit()
        assert 1 <= int(sixth.headers["retry-after"]) <= 60
        assert api.post("/api/v1/auth/login", data=wrong).status_code == 429  # still blocked
        # Only login is limited by IP: registering and refreshing are not.
        assert api.post("/api/v1/auth/register", json={
            "email": new_email(), "password": "Password123!", "full_name": "Other"
        }).status_code == 201


def test_rate_limit_headers_present():
    with running_lab(LAB, env={"RATE_LIMIT_LOGIN": "3"}) as base_url, httpx.Client(
        base_url=base_url, timeout=10, trust_env=False
    ) as api:
        email = register(api, new_email())["email"]
        login = {"username": email, "password": "Password123!"}
        remaining = []
        for _ in range(3):
            resp = api.post("/api/v1/auth/login", data=login)
            assert resp.status_code == 200, resp.text
            assert resp.headers["x-ratelimit-limit"] == "3"
            remaining.append(int(resp.headers["x-ratelimit-remaining"]))
        assert remaining == [2, 1, 0]
        blocked = api.post("/api/v1/auth/login", data=login)
        assert blocked.status_code == 429
        assert blocked.headers["x-ratelimit-limit"] == "3"
        assert blocked.headers["x-ratelimit-remaining"] == "0"
        assert "retry-after" in blocked.headers
        # A route that is not limited carries no such headers.
        health = api.get("/api/v1/health")
        assert "x-ratelimit-limit" not in health.headers


def test_forwarded_for_header_does_not_buy_more_attempts():
    # uvicorn is told not to rewrite the client address from proxy headers, so this proves the app
    # itself reads only the connection's address.
    env = {"RATE_LIMIT_LOGIN": "2", "UVICORN_PROXY_HEADERS": "false"}
    with running_lab(LAB, env=env) as base_url, httpx.Client(base_url=base_url, timeout=10, trust_env=False) as api:
        email = register(api, new_email())["email"]
        form = {"username": email, "password": "Password123!"}
        statuses = [
            api.post("/api/v1/auth/login", data=form, headers={"X-Forwarded-For": f"203.0.113.{n}"}).status_code
            for n in range(1, 5)
        ]
        assert statuses == [200, 200, 429, 429]


def test_the_start_command_of_the_readme_ignores_forwarded_for():
    # No UVICORN_PROXY_HEADERS here: the harness starts the lab as lab.toml says, which is the README's
    # command (`uvicorn app.main:app --no-proxy-headers`). Spoofed headers buy no extra attempts.
    readme = (lab_dir(LAB) / "README.md").read_text(encoding="utf-8")
    assert readme.count("uvicorn app.main:app --reload --no-proxy-headers") >= 2
    assert load_check_config(lab_dir(LAB))["uvicorn_args"] == ["--no-proxy-headers"]
    with running_lab(LAB, env={"RATE_LIMIT_LOGIN": "2"}) as base_url, httpx.Client(
        base_url=base_url, timeout=10, trust_env=False
    ) as api:
        email = register(api, new_email())["email"]
        form = {"username": email, "password": "Password123!"}
        statuses = [
            api.post("/api/v1/auth/login", data=form, headers={"X-Forwarded-For": f"1.2.3.{n}"}).status_code
            for n in range(1, 5)
        ]
        assert statuses == [200, 200, 429, 429]


# --- rate limiting: the task routes -------------------------------------------------------------


@pytest.fixture(scope="module")
def limited_api():
    """A lab where each user may call /tasks 3 times in a 4 second window (login is not the subject)."""
    env = {"RATE_LIMIT_API": "3", "RATE_LIMIT_WINDOW_SECONDS": "4", "RATE_LIMIT_LOGIN": "100000"}
    with running_lab(LAB, env=env) as base_url:
        with httpx.Client(base_url=base_url, timeout=10, trust_env=False) as client:
            yield client


def test_api_limit_is_per_user(limited_api):
    alice, bob = new_user(limited_api), new_user(limited_api)
    remaining = []
    for _ in range(3):
        resp = limited_api.get(TASKS, headers=alice)
        assert resp.status_code == 200, resp.text
        assert resp.headers["x-ratelimit-limit"] == "3"
        remaining.append(int(resp.headers["x-ratelimit-remaining"]))
    assert remaining == [2, 1, 0]
    blocked = limited_api.get(TASKS, headers=alice)
    body = problem(blocked)
    assert blocked.status_code == 429, blocked.text
    assert body["type"] == TYPE_RATE_LIMITED
    assert 1 <= int(blocked.headers["retry-after"]) <= 4
    assert (blocked.headers["x-ratelimit-limit"], blocked.headers["x-ratelimit-remaining"]) == ("3", "0")
    # Every /tasks route shares Alice's counter; Bob's is his own.
    assert limited_api.post(TASKS, json={"title": "x"}, headers=alice).status_code == 429
    assert limited_api.get(f"{TASKS}/1", headers=alice).status_code == 429
    bobs = limited_api.get(TASKS, headers=bob)
    assert bobs.status_code == 200 and bobs.headers["x-ratelimit-remaining"] == "2"
    # Other routes are not part of the API limit, so Alice can still ask who she is.
    assert limited_api.get("/api/v1/users/me", headers=alice).status_code == 200


def test_api_limit_needs_a_user_and_does_not_count_strangers(limited_api):
    for headers in ({}, {"Authorization": "Bearer garbage"}):
        resp = limited_api.get(TASKS, headers=headers)
        assert resp.status_code == 401, resp.text
        assert "x-ratelimit-limit" not in resp.headers


def test_a_new_window_starts_after_retry_after(limited_api):
    headers = new_user(limited_api)
    for _ in range(3):
        assert limited_api.get(TASKS, headers=headers).status_code == 200
    blocked = limited_api.get(TASKS, headers=headers)
    assert blocked.status_code == 429
    time.sleep(int(blocked.headers["retry-after"]) + 0.5)
    again = limited_api.get(TASKS, headers=headers)
    assert again.status_code == 200, again.text
    assert again.headers["x-ratelimit-remaining"] == "2"


STORE_SCRIPT = """
import asyncio

from app.core.rate_limit import InMemoryStore

now = 100.0
store = InMemoryStore(clock=lambda: now)


async def main():
    global now
    print([await store.hit("a", 10) for _ in range(3)])        # the window opens at the first hit
    now = 109.0
    print(await store.hit("a", 10), await store.ttl("a"))     # still the same window
    now = 110.0
    print(await store.hit("a", 10), await store.ttl("a"))     # a new window: the count starts over
    for number in range(500):
        await store.hit(f"stranger-{number}", 10)
    print(len(store.windows))
    now = 1000.0
    await store.hit("late", 10)
    print(len(store.windows))                                  # expired windows were dropped


asyncio.run(main())
"""


def test_in_memory_store_counts_per_window_and_drops_expired_windows():
    result = run_in_lab(LAB, ["uv", "run", "python", "-c", STORE_SCRIPT], with_services=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip().splitlines() == ["[1, 2, 3]", "4 1", "1 10", "501", "1"], result.stdout


# --- the bulk seed ------------------------------------------------------------------------------

BULK_SCRIPT = """
import asyncio
import subprocess
import sys

from sqlalchemy import text

from app.db.session import SessionFactory, engine


def seed(count: int) -> None:
    subprocess.run([sys.executable, "-m", "app.seed", "--bulk", str(count)], check=True)


async def totals() -> list:
    async with SessionFactory() as session:
        rows = await session.execute(text("SELECT count(*), count(DISTINCT owner_id) FROM tasks"))
        return [tuple(row) for row in rows]


async def main():
    seed(11000)  # three batches
    seed(11000)  # again: nothing new
    print(await totals())
    seed(11500)  # asking for more adds only the missing ones
    print(await totals())
    await engine.dispose()


asyncio.run(main())
"""


def test_bulk_seed_is_idempotent_and_uses_one_user():
    result = run_in_lab(LAB, ["uv", "run", "python", "-c", BULK_SCRIPT])
    assert result.returncode == 0, result.stdout + result.stderr
    totals = [line for line in result.stdout.splitlines() if line.startswith("[")]
    assert totals == ["[(11000, 1)]", "[(11500, 1)]"], result.stdout
