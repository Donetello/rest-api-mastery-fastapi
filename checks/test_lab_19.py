"""Lab 19: Redis caches the two task reads per user (versioned keys, bumped after the commit of every write),
the rate limiter keeps its counters in Redis and survives an API restart, and the API is observable: a request
id on every response and log line, JSON logs without secrets, Prometheus metrics labelled by route template,
and a readiness route that names the dependency that is down. Redis stopped never breaks the API. The lab's own
suite (real Redis from Compose, database 15) passes."""

import json
import re
import subprocess
import time
import tomllib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
import pytest
import yaml

from harness import free_port_environment, lab_dir, run_in_lab
from helpers import auth_headers, problem, register

LAB = 19
TASKS = "/api/v1/tasks"
READY = "/api/v1/health/ready"


@pytest.fixture(scope="module")
def lab_env() -> dict[str, str]:
    """Ports, a Compose project name (to find the containers), and room for several sign-ins."""
    return {
        **free_port_environment(),
        "COMPOSE_PROJECT_NAME": f"check-lab19-{uuid.uuid4().hex[:8]}",
        "RATE_LIMIT_LOGIN": "50",  # the default is five a minute per address; this module signs in often
    }


def container(lab_env: dict[str, str], service: str) -> str:
    found = subprocess.run(
        [
            "docker", "ps", "-aq",
            "--filter", f"label=com.docker.compose.project={lab_env['COMPOSE_PROJECT_NAME']}",
            "--filter", f"label=com.docker.compose.service={service}",
        ],  # fmt: skip
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert len(found) == 1, (service, found)
    return found[0]


def wait_until(condition, seconds: float, what: str) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.3)
    raise AssertionError(f"after {seconds} s: {what}")


def answers(api: httpx.Client, path: str, status: int = 200) -> bool:
    try:
        return api.get(path).status_code == status
    except httpx.TransportError:
        return False


@contextmanager
def service_stopped(api: httpx.Client, lab_env: dict[str, str], service: str) -> Iterator[None]:
    """Stop one Compose service for the duration of a block, and wait until the API is ready again."""
    identifier = container(lab_env, service)
    subprocess.run(["docker", "stop", "-t", "1", identifier], capture_output=True, check=True)
    try:
        yield
    finally:
        subprocess.run(["docker", "start", identifier], capture_output=True, check=True)
        wait_until(lambda: answers(api, READY), 40, f"{service} did not come back")


def new_user(api: httpx.Client, label: str) -> dict:
    email = f"{label}-{uuid.uuid4().hex[:10]}@example.com"
    register(api, email)
    return {"email": email, "headers": auth_headers(api, email)}


@pytest.fixture(scope="module")
def alice(api: httpx.Client) -> dict:
    return new_user(api, "alice")


@pytest.fixture(scope="module")
def bob(api: httpx.Client) -> dict:
    return new_user(api, "bob")


def make_task(api: httpx.Client, user: dict, title: str = "Cache me") -> int:
    response = api.post(TASKS, json={"title": title}, headers=user["headers"])
    assert response.status_code == 201, response.text
    return response.json()["id"]


def read(api: httpx.Client, user: dict, path: str) -> httpx.Response:
    return api.get(path, headers=user["headers"])


def titles(response: httpx.Response) -> list[str]:
    return [task["title"] for task in response.json()["items"]]


def api_logs(lab_env: dict[str, str]) -> list[str]:
    result = subprocess.run(
        ["docker", "logs", container(lab_env, "api")],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,  # one stream, in the order it was written
        text=True, encoding="utf-8", errors="replace", check=True,
    )  # fmt: skip
    return result.stdout.splitlines()


def json_lines(lab_env: dict[str, str]) -> list[dict]:
    """Every log line since the last start of the API, parsed. (Alembic prints plain lines first.)"""
    lines = [line for line in api_logs(lab_env) if line.strip()]
    last_migration = max(i for i, line in enumerate(lines) if "[alembic" in line)
    return [json.loads(line) for line in lines[last_migration + 1 :]]  # a plain line is a failure


def test_second_get_is_a_cache_hit(api, alice):
    task_id = make_task(api, alice)  # a write: whatever was cached for alice is gone

    first = read(api, alice, TASKS)
    second = read(api, alice, TASKS)

    assert (first.status_code, first.headers["x-cache"]) == (200, "miss")
    assert (second.status_code, second.headers["x-cache"]) == (200, "hit")
    assert second.content == first.content  # the cached body is the body
    assert second.headers["content-type"].startswith("application/json")
    assert "x-ratelimit-remaining" in second.headers  # a hit is still counted by the limiter

    reordered = read(api, alice, f"{TASKS}?offset=0&limit=7")
    same_query = read(api, alice, f"{TASKS}?limit=7&offset=0")
    assert (reordered.headers["x-cache"], same_query.headers["x-cache"]) == ("miss", "hit")  # same query

    item = f"{TASKS}/{task_id}"
    assert read(api, alice, item).headers["x-cache"] == "miss"
    hit = read(api, alice, item)
    assert hit.headers["x-cache"] == "hit" and hit.json()["id"] == task_id

    assert "x-cache" not in api.get("/api/v1/health").headers  # the two reads only
    assert "x-cache" not in api.get("/api/v1/users/me", headers=alice["headers"]).headers


def test_write_invalidates_list_and_item(api, alice):
    task_id = make_task(api, alice, "Before")
    item = f"{TASKS}/{task_id}"

    def warm() -> None:
        assert read(api, alice, TASKS).headers["x-cache"] in ("hit", "miss")
        assert read(api, alice, item).headers["x-cache"] in ("hit", "miss")
        assert read(api, alice, TASKS).headers["x-cache"] == "hit"
        assert read(api, alice, item).headers["x-cache"] == "hit"

    for name, write in {
        "PATCH": lambda: api.patch(item, json={"title": "Patched"}, headers=alice["headers"]),
        "PUT": lambda: api.put(item, json={"title": "Replaced"}, headers=alice["headers"]),
        "POST": lambda: api.post(TASKS, json={"title": "Newcomer"}, headers=alice["headers"]),
    }.items():
        warm()
        assert write().status_code in (200, 201), name
        fresh_list, fresh_item = read(api, alice, TASKS), read(api, alice, item)
        assert (fresh_list.headers["x-cache"], fresh_item.headers["x-cache"]) == ("miss", "miss"), name
        if name == "PATCH":
            assert fresh_item.json()["title"] == "Patched" and "Patched" in titles(fresh_list)
        if name == "PUT":
            assert fresh_item.json()["title"] == "Replaced" and "Replaced" in titles(fresh_list)
        if name == "POST":
            assert "Newcomer" in titles(fresh_list)

    warm()
    assert api.delete(item, headers=alice["headers"]).status_code == 204
    assert "Replaced" not in titles(read(api, alice, TASKS))  # the list forgot it
    gone = read(api, alice, item)
    assert gone.status_code == 404 and problem(gone)["status"] == 404  # and so did the item


def test_cache_is_per_user(api, alice, bob):
    task_id = make_task(api, alice, "Alice only")
    for _ in range(2):  # the second one is served from the cache
        assert "Alice only" in titles(read(api, alice, TASKS))
    assert read(api, alice, f"{TASKS}/{task_id}").status_code == 200
    assert read(api, alice, f"{TASKS}/{task_id}").headers["x-cache"] == "hit"

    bobs = read(api, bob, TASKS)
    assert bobs.headers["x-cache"] == "miss"  # alice's cached page is not bob's
    assert "Alice only" not in titles(bobs) and "Alice only" not in bobs.text
    stolen = read(api, bob, f"{TASKS}/{task_id}")
    assert stolen.status_code == 404 and "x-cache" not in stolen.headers  # errors are never cached
    assert problem(stolen)["status"] == 404

    unauthenticated = api.get(TASKS)
    assert unauthenticated.status_code == 401 and "x-cache" not in unauthenticated.headers
    assert "Alice only" not in unauthenticated.text


def test_api_works_with_redis_stopped(api, alice, lab_env):
    task_id = make_task(api, alice, "Before the outage")
    with service_stopped(api, lab_env, "redis"):
        first = read(api, alice, TASKS)
        second = read(api, alice, TASKS)
        assert (first.status_code, first.headers["x-cache"]) == (200, "miss")
        assert (second.status_code, second.headers["x-cache"]) == (200, "miss")  # nothing to hit
        assert "Before the outage" in titles(first)
        assert read(api, alice, f"{TASKS}/{task_id}").status_code == 200
        created = api.post(TASKS, json={"title": "During the outage"}, headers=alice["headers"])
        assert created.status_code == 201  # writes work too, and nothing raised
        assert "During the outage" in titles(read(api, alice, TASKS))
        assert api.get("/api/v1/health").json() == {"status": "ok"}  # liveness does not ask Redis

    back = read(api, alice, TASKS)  # Redis is back, and empty: nothing stale can be in it
    assert "During the outage" in titles(back)
    assert read(api, alice, TASKS).headers["x-cache"] == "hit"


def test_login_is_refused_not_unlimited_when_redis_is_stopped(api, alice, lab_env):
    """The login limiter fails closed: no counter, no password guessing. The API limiter fails open."""
    with service_stopped(api, lab_env, "redis"):
        refused = api.post(
            "/api/v1/auth/login", data={"username": alice["email"], "password": "Password123!"}
        )
        assert refused.status_code == 503, refused.text
        assert problem(refused)["status"] == 503
    assert api.post(
        "/api/v1/auth/login", data={"username": alice["email"], "password": "Password123!"}
    ).status_code == 200


def test_ready_is_503_when_redis_stopped_and_names_it(api, lab_env):
    ok = api.get(READY)
    assert ok.status_code == 200 and ok.json() == {"status": "ok"}

    with service_stopped(api, lab_env, "redis"):
        down = api.get(READY)
        body = problem(down)
        assert down.status_code == 503 and body["status"] == 503
        assert "redis" in body["detail"].lower() and "database" not in body["detail"].lower()
        assert api.get("/api/v1/health").json() == {"status": "ok"}  # liveness is a different question

    assert api.get(READY).json() == {"status": "ok"}


def test_rate_limit_survives_api_restart(api, lab_env):
    user = new_user(api, "restart")  # a fresh window, so it cannot end halfway through the test

    def remaining() -> int:
        response = read(api, user, TASKS)
        assert response.status_code == 200
        return int(response.headers["x-ratelimit-remaining"])

    first, second = remaining(), remaining()
    assert second == first - 1

    subprocess.run(["docker", "restart", "-t", "5", container(lab_env, "api")], capture_output=True, check=True)
    wait_until(lambda: answers(api, "/api/v1/health"), 60, "the API did not come back")

    assert remaining() == second - 1  # the counter lived in Redis, not in the process that was restarted


def test_request_id_echoed_and_generated(api):
    echoed = api.get("/api/v1/health", headers={"X-Request-ID": "trace-me-42"})
    assert echoed.headers["x-request-id"] == "trace-me-42"

    one, two = api.get("/api/v1/health"), api.get("/api/v1/health")
    for generated in (one, two):
        assert re.fullmatch(r"[0-9a-f]{32}", generated.headers["x-request-id"]), generated.headers
    assert one.headers["x-request-id"] != two.headers["x-request-id"]

    for hostile in ("has spaces in it", "x" * 200, "semi;colon"):  # never copied into logs and headers
        replaced = api.get("/api/v1/health", headers={"X-Request-ID": hostile})
        assert replaced.headers["x-request-id"] != hostile
        assert re.fullmatch(r"[0-9a-f]{32}", replaced.headers["x-request-id"])

    for error in (api.get("/api/v1/nothing-here"), api.get(TASKS), api.post(TASKS, json={})):
        assert error.status_code in (401, 404, 422)  # a problem document, and still an id
        assert problem(error) and re.fullmatch(r"[0-9a-f]{32}", error.headers["x-request-id"])


def test_logs_are_json_with_request_id(api, alice, lab_env):
    request_id = f"check-{uuid.uuid4().hex[:12]}"
    task_id = make_task(api, alice, "Logged")
    ok = api.get(f"{TASKS}/{task_id}", headers={**alice["headers"], "X-Request-ID": request_id})
    missing = api.get(f"{TASKS}/2000000000", headers={**alice["headers"], "X-Request-ID": request_id + "-404"})
    api.get("/api/v1/health")
    api.get("/metrics")
    assert ok.status_code == 200 and missing.status_code == 404

    records = json_lines(lab_env)  # raises unless every line after the first JSON one is JSON
    for record in records:
        for key in ("timestamp", "level", "logger", "message", "request_id"):
            assert key in record, record
    access = [r for r in records if r["logger"] == "app.access" and r["request_id"] == request_id]
    assert len(access) == 1, access
    entry = access[0]
    assert (entry["method"], entry["path"], entry["status"]) == ("GET", f"{TASKS}/{task_id}", 200)
    assert isinstance(entry["duration_ms"], (int, float)) and entry["duration_ms"] >= 0
    assert isinstance(entry["user_id"], int) and entry["level"] == "INFO"
    not_found = [r for r in records if r.get("request_id") == request_id + "-404" and r["logger"] == "app.access"]
    assert [r["status"] for r in not_found] == [404]  # the same line for an error answer
    paths = {r.get("path") for r in records if r["logger"] == "app.access"}
    assert "/api/v1/health" not in paths and "/metrics" not in paths  # probes would flood the log
    assert any(r["logger"].startswith("uvicorn") for r in records)  # uvicorn's own lines, same format


def test_logs_never_contain_passwords_or_tokens(api, lab_env):
    password = f"Pw-{uuid.uuid4().hex}-Zz9!"
    email = f"secret-{uuid.uuid4().hex[:10]}@example.com"
    register(api, email, password=password)
    login = api.post("/api/v1/auth/login", data={"username": email, "password": password})
    assert login.status_code == 200
    tokens = login.json()
    query_secret = f"qs{uuid.uuid4().hex}"
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    api.get(f"{TASKS}?access_token={query_secret}&password={query_secret}", headers=headers)  # a 422
    api.get(TASKS, headers={**headers, "Cookie": f"session={query_secret}"})
    api.post("/api/v1/auth/login", data={"username": email, "password": "wrong-" + password})

    text = "\n".join(api_logs(lab_env))
    assert '"/api/v1/auth/login"' in text and '"status": 200' in text  # the logins were logged, so this means something
    for secret in (password, "wrong-" + password, tokens["access_token"], tokens["refresh_token"], query_secret):
        assert secret not in text
    assert "Bearer" not in text and "authorization" not in text.lower() and "cookie" not in text.lower()


def test_metrics_exposes_request_histogram_by_route_template(api, alice):
    first, second = make_task(api, alice, "Label"), make_task(api, alice, "Label two")
    for task_id in (first, second):
        assert read(api, alice, f"{TASKS}/{task_id}").status_code == 200
    api.get("/api/v1/never-seen-before-9731")

    response = api.get("/metrics")
    text = response.text
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert re.search(
        r'^http_request_duration_seconds_bucket\{[^}]*method="GET"[^}]*route="/api/v1/tasks/\{task_id\}"[^}]*status="200"',
        text, re.MULTILINE,
    ), text[-1500:]  # fmt: skip
    assert re.search(r'^http_request_duration_seconds_count\{[^}]*route="/api/v1/tasks/\{task_id\}"', text, re.MULTILINE)
    assert re.search(r'^http_requests_total\{[^}]*method="POST"[^}]*route="/api/v1/tasks"[^}]*status="201"', text, re.MULTILINE)
    assert f"/api/v1/tasks/{first}" not in text and f"/api/v1/tasks/{second}" not in text
    assert 'route="unmatched"' in text and "never-seen-before-9731" not in text  # a bounded set of label values

    document = api.get("/openapi.json").json()
    assert not [path for path in document["paths"] if "metrics" in path]  # not part of the API
    assert api.get("/api/v1/metrics").status_code == 404  # at the application root, not under /api/v1


def test_health_is_liveness_and_the_contract_has_nothing_pending(api):
    assert api.get("/api/v1/health").json() == {"status": "ok"}
    folder = lab_dir(LAB)
    committed = (folder / "openapi.json").read_text(encoding="utf-8")
    assert api.get("/openapi.json").json() == json.loads(committed)
    assert READY.removeprefix("/api/v1") in {p.removeprefix("/api/v1") for p in json.loads(committed)["paths"]}

    pending = (folder / "contract" / "pending.txt").read_text(encoding="utf-8").splitlines()
    assert [line for line in pending if line.strip() and not line.lstrip().startswith("#")] == []
    result = run_in_lab(
        LAB,
        ["uv", "run", "python", "-m", "scripts.contract_check", "contract/openapi.yaml", "openapi.json"],
        with_services=False,
    )
    assert result.returncode == 0 and "OK" in result.stdout, result.stdout[-2000:] + result.stderr[-1000:]


def test_lab_suite_passes():
    result = run_in_lab(LAB, ["uv", "run", "pytest", "-q"])
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-2000:]
    assert re.search(r"\d+ passed", result.stdout), result.stdout[-1000:]
    assert "Required test coverage of 85% reached" in result.stdout


def test_redis_is_pinned_on_loopback_and_the_api_waits_for_it():
    folder = lab_dir(LAB)
    compose = yaml.safe_load((folder / "compose.yaml").read_text(encoding="utf-8"))["services"]
    redis = compose["redis"]
    assert re.fullmatch(r"redis:\d+\.\d+\.\d+-alpine[\d.]*", redis["image"]), redis["image"]  # never latest
    assert redis["ports"] == ["127.0.0.1:${REDIS_PORT:-6379}:6379"]
    assert "healthcheck" in redis and "volumes" not in redis  # nothing to keep: it is a cache
    api = compose["api"]
    assert api["depends_on"]["redis"] == {"condition": "service_healthy"}
    assert api["environment"]["REDIS_URL"] == "redis://redis:6379/0"
    assert "CACHE_ENABLED" in api["environment"] and "RATE_LIMIT_API" in api["environment"]
    with open(folder / "lab.toml", "rb") as file:
        config = tomllib.load(file)["check"]
    assert config["mode"] == "compose" and "redis" in config["services"]
    assert "--no-proxy-headers" in (folder / "scripts" / "start.sh").read_text(encoding="utf-8")


def test_dependencies_settings_and_ci_know_about_redis():
    folder = lab_dir(LAB)
    requirements = (folder / "requirements.txt").read_text(encoding="utf-8")
    for package in ("redis", "prometheus-client"):
        assert re.search(rf"^{package}==\d+\.\d+\.\d+", requirements, re.MULTILINE), package
    example = (folder / ".env.example").read_text(encoding="utf-8")
    for name in ("REDIS_PORT=6379", "CACHE_TTL_SECONDS", "CACHE_ENABLED", "LOG_FORMAT"):
        assert name in example, name
    ci = yaml.safe_load((folder / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    redis = ci["jobs"]["test"]["services"]["redis"]
    assert re.fullmatch(r"redis:\d+\.\d+\.\d+-alpine[\d.]*", redis["image"]) and "redis-cli ping" in redis["options"]


def test_load_test_runs_from_docker_and_is_documented():
    folder = lab_dir(LAB)
    compose = yaml.safe_load((folder / "compose.yaml").read_text(encoding="utf-8"))["services"]
    k6 = compose["loadtest"]
    assert re.fullmatch(r"grafana/k6:\d+\.\d+\.\d+", k6["image"]), k6["image"]  # pinned, nothing installed locally
    assert k6["profiles"] == ["loadtest"]
    assert (folder / "loadtest" / "tasks.js").is_file() and (folder / "loadtest" / "README.md").is_file()
    script = (folder / "loadtest" / "tasks.js").read_text(encoding="utf-8")
    assert "/api/v1/auth/login" in script and "/api/v1/tasks" in script and "setup" in script
    words = (folder / "loadtest" / "README.md").read_text(encoding="utf-8")
    for needed in ("docker compose run --rm --no-deps loadtest", "RATE_LIMIT_API", "CACHE_ENABLED=false", "before", "after"):
        assert needed.lower() in words.lower(), needed
    assert (folder / "loadtest" / "cache-off.env").is_file() and (folder / "loadtest" / "loadtest.env").is_file()


def test_readmes_state_the_decisions():
    folder = lab_dir(LAB)
    readme = (folder / "README.md").read_text(encoding="utf-8")
    for needed in ("after the commit", "fails open", "fails closed", "in memory", "/metrics", "monitoring network",
                   "X-Cache", "X-Request-ID", "LOG_FORMAT=console", "Lua"):  # fmt: skip
        assert needed.lower() in readme.lower(), needed
    deploy = (folder / "deploy" / "README.md").read_text(encoding="utf-8")
    assert "/metrics" in deploy and "monitoring network" in deploy.lower()
    assert "/api/v1/health" in deploy and "readiness" in deploy.lower() and "liveness" in deploy.lower()


def test_the_blueprint_keeps_the_liveness_check_and_has_no_redis_to_cache_in():
    blueprint = yaml.safe_load((lab_dir(LAB) / "render.yaml").read_text(encoding="utf-8"))
    (service,) = blueprint["services"]
    assert service["healthCheckPath"] == "/api/v1/health"  # liveness: a Redis outage must not restart the API
    variables = {item["key"]: item for item in service["envVars"]}
    assert variables["CACHE_ENABLED"]["value"] == "false"
    assert [key for key, item in variables.items() if "value" in item] == ["ENVIRONMENT", "CACHE_ENABLED"]


def test_the_checkpoint_scripts_exist_and_the_image_still_holds_only_the_application():
    folder = lab_dir(LAB)
    for script in ("scripts/cache_demo.py", "scripts/probe.py"):
        assert (folder / script).is_file(), script
    rules = (folder / ".dockerignore").read_text(encoding="utf-8")
    assert "!loadtest" not in rules and "!scripts/cache_demo" not in rules  # nothing new rides into the image
