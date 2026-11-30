"""Lab 17: the API calls another service (a stand-in notification service in its own container) when a
task becomes done, from a background task after the commit, and survives that service failing, being
slow, or being gone. A time limit, at most three attempts with a short backoff, no retry of a 4xx, a
fallback that only logs. CORS is off until origins are configured. Nothing public changed: the OpenAPI
document and the contract check are as in lab 16. The lab's own suite (respx, no real network) passes."""

import json
import re
import subprocess
import time
import uuid
from collections.abc import Callable, Iterator

import httpx
import pytest

from harness import free_port_environment, lab_dir, run_in_lab, running_lab
from helpers import auth_headers, register

LAB = 17
TASKS = "/api/v1/tasks"
ALLOWED_ORIGIN = "http://localhost:3000"
OTHER_ORIGIN = "http://other.example"


@pytest.fixture(scope="module")
def lab_env() -> dict[str, str]:
    """Ports for the lab, and a Compose project name the check can use to find the notify container."""
    return {**free_port_environment(), "COMPOSE_PROJECT_NAME": f"check-lab17-{uuid.uuid4().hex[:8]}"}


@pytest.fixture
def notify(api: httpx.Client, lab_env: dict[str, str]) -> Iterator[httpx.Client]:
    """The notification service itself, reset before the test (and left clean after it)."""
    with httpx.Client(
        base_url=f"http://127.0.0.1:{lab_env['NOTIFY_PORT']}", timeout=10, trust_env=False
    ) as client:
        client.post("/_control", json={"reset": True}).raise_for_status()
        yield client
        client.post("/_control", json={"reset": True})


@pytest.fixture(scope="module")
def user(api: httpx.Client) -> dict:
    """One new account for the module (the API allows five sign-ins a minute); each test makes its own tasks."""
    email = f"notify-{uuid.uuid4().hex[:10]}@example.com"
    register(api, email)
    return {"email": email, "headers": auth_headers(api, email)}


def control(notify: httpx.Client) -> dict:
    return notify.get("/_control").json()


def wait_until(condition: Callable[[], bool], seconds: float, what: str) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.1)
    raise AssertionError(f"after {seconds} s: {what}")


def new_task(api: httpx.Client, user: dict, **fields: object) -> int:
    response = api.post(TASKS, json={"title": "Write the report", **fields}, headers=user["headers"])
    assert response.status_code == 201, response.text
    return response.json()["id"]


def patch_done(api: httpx.Client, user: dict, task_id: int) -> tuple[httpx.Response, float]:
    """PATCH the task to done; return the response and how long the answer took."""
    started = time.perf_counter()
    response = api.patch(f"{TASKS}/{task_id}", json={"status": "done"}, headers=user["headers"])
    return response, time.perf_counter() - started


def test_completing_a_task_sends_one_notification(api, notify, user):
    task_id = new_task(api, user, title="Ship the lab")

    response, _ = patch_done(api, user, task_id)

    assert response.status_code == 200 and response.json()["status"] == "done"
    wait_until(lambda: len(notify.get("/notifications").json()) == 1, 5, "no notification arrived")
    time.sleep(1)  # a second one would have been sent by now
    received = notify.get("/notifications").json()
    assert len(received) == 1 and control(notify)["calls"] == 1
    assert received[0]["user_email"] == user["email"]
    assert "Ship the lab" in received[0]["message"]

    done_at_creation = new_task(api, user, title="Born done", status="done")  # create with done
    put = api.put(
        f"{TASKS}/{new_task(api, user)}",
        json={"title": "Replaced", "status": "done"},
        headers=user["headers"],
    )  # PUT that moves it to done
    assert done_at_creation and put.status_code == 200
    wait_until(lambda: len(notify.get("/notifications").json()) == 3, 5, "create and PUT not sent")


def test_not_sent_when_status_unchanged(api, notify, user):
    done_id = new_task(api, user, status="done")
    open_id = new_task(api, user)
    wait_until(lambda: len(notify.get("/notifications").json()) == 1, 5, "the first one is missing")
    notify.post("/_control", json={"reset": True})

    headers = user["headers"]
    assert api.patch(f"{TASKS}/{done_id}", json={"status": "done"}, headers=headers).status_code == 200
    assert api.patch(f"{TASKS}/{done_id}", json={"title": "Renamed"}, headers=headers).status_code == 200
    put = {"title": "Replaced", "status": "done"}
    assert api.put(f"{TASKS}/{done_id}", json=put, headers=headers).status_code == 200
    assert api.patch(f"{TASKS}/{open_id}", json={"status": "in_progress"}, headers=headers).status_code == 200
    assert api.patch(f"{TASKS}/{open_id}", json={"status": "finished"}, headers=headers).status_code == 422

    time.sleep(1.5)  # longer than the whole retry schedule
    assert control(notify)["calls"] == 0


def test_two_failures_then_success_delivers_once(api, notify, user):
    task_id = new_task(api, user)
    notify.post("/_control", json={"fail_next": 2}).raise_for_status()

    response, _ = patch_done(api, user, task_id)

    assert response.status_code == 200
    wait_until(lambda: len(notify.get("/notifications").json()) == 1, 5, "never delivered")
    time.sleep(1)
    state = control(notify)
    assert (state["calls"], state["received"], state["fail_next"]) == (3, 1, 0)


def test_patch_still_200_fast_when_service_is_down(api, notify, user, lab_env):
    task_id = new_task(api, user)
    containers = subprocess.run(
        [
            "docker", "ps", "-q",
            "--filter", f"label=com.docker.compose.project={lab_env['COMPOSE_PROJECT_NAME']}",
            "--filter", "label=com.docker.compose.service=notify",
        ],  # fmt: skip
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert len(containers) == 1, containers
    subprocess.run(["docker", "stop", "-t", "1", containers[0]], capture_output=True, check=True)
    try:
        response, seconds = patch_done(api, user, task_id)

        assert response.status_code == 200 and response.json()["status"] == "done"
        assert seconds < 1.0, f"the PATCH waited {seconds:.2f} s for a service that is gone"
        time.sleep(1.5)  # the background retries run out; the API is still fine
        assert api.get(f"{TASKS}/{task_id}", headers=user["headers"]).json()["status"] == "done"
        assert api.get("/api/v1/health").json() == {"status": "ok"}
    finally:
        subprocess.run(["docker", "start", containers[0]], capture_output=True, check=True)
        wait_until(lambda: _answers(notify), 30, "the notification service did not come back")


def _answers(notify: httpx.Client) -> bool:
    try:
        return notify.get("/_control").status_code == 200
    except httpx.TransportError:
        return False


def test_slow_service_times_out_and_gives_up(api, notify, user):
    task_id = new_task(api, user)
    notify.post("/_control", json={"delay_ms": 3000}).raise_for_status()

    response, seconds = patch_done(api, user, task_id)

    assert response.status_code == 200 and seconds < 1.0  # the notification is not the request's business
    wait_until(lambda: control(notify)["calls"] == 3, 12, "three attempts were not made")
    time.sleep(2.5)  # a fourth attempt would have started by now
    assert control(notify)["calls"] == 3
    notify.post("/_control", json={"delay_ms": 0})


def test_4xx_is_not_retried(api, notify, user):
    task_id = new_task(api, user)
    notify.post("/_control", json={"fail_next": 5, "fail_status": 400}).raise_for_status()

    response, _ = patch_done(api, user, task_id)

    assert response.status_code == 200
    wait_until(lambda: control(notify)["calls"] >= 1, 5, "the call never arrived")
    time.sleep(1.5)  # longer than the 0.2 s and 0.4 s pauses
    state = control(notify)
    assert (state["calls"], state["fail_next"], state["received"]) == (1, 4, 0)


def test_cors_preflight_allowed_for_configured_origin_only():
    env = {**free_port_environment(), "CORS_ORIGINS": f"{ALLOWED_ORIGIN}, http://localhost:5173"}
    request = {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}
    with running_lab(LAB, env=env) as base_url:
        allowed = httpx.options(
            base_url + TASKS, headers={"Origin": ALLOWED_ORIGIN, **request}, trust_env=False
        )
        other = httpx.options(
            base_url + TASKS, headers={"Origin": OTHER_ORIGIN, **request}, trust_env=False
        )
        plain = httpx.get(
            base_url + "/api/v1/health", headers={"Origin": ALLOWED_ORIGIN}, trust_env=False
        )

    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    assert "authorization" in allowed.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-origin" not in other.headers
    assert other.status_code == 400  # Starlette refuses a preflight from an origin it does not know
    assert plain.headers["access-control-allow-origin"] == ALLOWED_ORIGIN  # simple requests too
    assert "access-control-allow-credentials" not in allowed.headers


def test_cors_is_off_when_no_origin_is_configured(api):
    response = api.options(
        TASKS,
        headers={"Origin": ALLOWED_ORIGIN, "Access-Control-Request-Method": "GET"},
    )

    assert "access-control-allow-origin" not in response.headers


def test_nothing_public_changed_the_document_and_contract_check_are_lab_16s(api):
    committed = (lab_dir(LAB) / "openapi.json").read_text(encoding="utf-8")
    assert committed == (lab_dir(16) / "openapi.json").read_text(encoding="utf-8")
    assert api.get("/openapi.json").json() == json.loads(committed)

    result = run_in_lab(
        LAB,
        ["uv", "run", "python", "-m", "scripts.contract_check", "contract/openapi.yaml", "openapi.json"],
        with_services=False,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    assert "OK" in result.stdout


def test_lab_suite_passes():
    result = run_in_lab(LAB, ["uv", "run", "pytest", "-q"])
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-2000:]
    assert re.search(r"\d+ passed", result.stdout), result.stdout[-1000:]
    assert "Required test coverage of 85% reached" in result.stdout


def test_the_notification_service_is_a_pinned_non_root_stand_in_on_loopback():
    folder = lab_dir(LAB)
    dockerfile = (folder / "notification_service" / "Dockerfile").read_text(encoding="utf-8")
    base = re.search(r"^FROM (\S+)", dockerfile, re.MULTILINE).group(1)
    assert ":" in base and not base.endswith(":latest"), base
    assert re.search(r"^USER (?!root)\S+", dockerfile, re.MULTILINE)
    compose = (folder / "compose.yaml").read_text(encoding="utf-8")
    assert '"127.0.0.1:${NOTIFY_PORT:-8100}:8000"' in compose
    assert "build: ./notification_service" in compose and "healthcheck:" in compose.split("notify:")[1]
    readme = (folder / "README.md").read_text(encoding="utf-8")
    assert "stand-in" in readme and "public internet" in readme


def test_settings_files_document_the_new_variables_and_dependencies():
    folder = lab_dir(LAB)
    example = (folder / ".env.example").read_text(encoding="utf-8")
    assert "NOTIFY_PORT=8100" in example and "CORS_ORIGINS" in example and "comma" in example
    requirements = (folder / "requirements.txt").read_text(encoding="utf-8")
    assert re.search(r"^httpx==\d", requirements, re.MULTILINE)  # now a runtime dependency
    assert "respx" not in requirements  # a test tool only
    assert re.search(r'"respx==\d+\.\d+\.\d+"', (folder / "pyproject.toml").read_text(encoding="utf-8"))


def test_the_versioning_document_covers_the_policy():
    text = (lab_dir(LAB) / "docs" / "api-versioning.md").read_text(encoding="utf-8")
    for needed in ("/api/v1", "/api/v2", "breaking", "1.0.0", "1.1.0", "Deprecation: @", "Sunset: ",
                   "RFC 9745", "RFC 8594", "rate limiting", "gateway"):
        assert needed.lower() in text.lower(), needed
    assert len(re.findall(r"^- ", text.split("Breaking (")[1].split("Non-breaking")[0], re.MULTILINE)) >= 2
    assert len(re.findall(r"^- ", text.split("Non-breaking")[1].split("Clients that")[0], re.MULTILINE)) >= 2
