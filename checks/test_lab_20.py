"""Lab 20: the finished Task Management API is proven complete end to end, without clicking a button.

One command, `python scripts/validate.py`, brings the stack up from nothing, seeds it, runs the lab's own suite, checks
the live API against the contract, runs a Newman collection of more than 25 assertions (negative cases included) in a
container, runs ruff, and removes everything it started. SECURITY-CHECKLIST.md names, for each of the ten OWASP API
risks, a file and a test that exist. The API itself is lab 19's: the contract is unchanged and nothing is pending."""

import json
import re
import subprocess
import sys
import tomllib
import uuid

import httpx
import pytest
import yaml

from harness import free_port_environment, lab_dir, run_in_lab
from helpers import auth_headers

LAB = 20
TASKS = "/api/v1/tasks"
STAGES = [
    "stack up and healthy",
    "seed",
    "lab test suite",
    "contract check",
    "e2e collection",
    "ruff",
    "tear down",
]
STAGE_LINE = re.compile(r"^(PASS|FAIL)  (.+?)  \((\d+)s\)$")
NEGATIVE_CASES = {  # a word of the request's name, and the status its test must assert
    "no token": "401",
    "another user's task": "404",
    "invalid body": "422",
    "bad refresh token": "401",
    "logged-out refresh token": "401",
}
CHECKLIST_STATUSES = {"done", "not applicable"}
CHECKLIST_ROW = re.compile(r"^\|\s*(API\d+):2023")


@pytest.fixture(scope="module")
def lab_env() -> dict[str, str]:
    """Ports, a Compose project name (to find the containers), and room for a few sign-ins."""
    return {
        **free_port_environment(),
        "COMPOSE_PROJECT_NAME": f"check-lab20-{uuid.uuid4().hex[:8]}",
        "RATE_LIMIT_LOGIN": "50",  # the default is five a minute per address
    }


def docker_ids(kind: str, project: str) -> str:
    """The ids of the containers, volumes or networks a Compose project owns (empty: none left)."""
    command = {"container": ["ps", "-aq"], "volume": ["volume", "ls", "-q"], "network": ["network", "ls", "-q"]}
    return subprocess.run(
        ["docker", *command[kind], "--filter", f"label=com.docker.compose.project={project}"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip


def collection() -> dict:
    path = lab_dir(LAB) / "e2e" / "task-api-e2e.postman_collection.json"
    return json.loads(path.read_text(encoding="utf-8"))


def requests_of(node: dict) -> list[dict]:
    """Every request item of the collection, folders flattened, in the order Newman runs them."""
    if "item" not in node:
        return [node]
    return [request for child in node["item"] for request in requests_of(child)]


def scripts_of(item: dict) -> str:
    return "\n".join("\n".join(event["script"]["exec"]) for event in item.get("event", []))


def checklist_rows() -> list[list[str]]:
    text = (lab_dir(LAB) / "SECURITY-CHECKLIST.md").read_text(encoding="utf-8")
    return [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if CHECKLIST_ROW.match(line)
    ]


def test_validate_script_exits_zero():
    project = f"check-lab20-validate-{uuid.uuid4().hex[:8]}"
    result = run_in_lab(
        LAB,
        [sys.executable, "scripts/validate.py"],  # the script is standard library only: no uv needed to start it
        with_services=False,
        # The same name twice: validate.py takes the second (never the first), the harness's own
        # safety net removes whatever carries the first.
        env={"COMPOSE_PROJECT_NAME": project, "VALIDATE_PROJECT_NAME": project},
    )
    report = result.stdout + result.stderr
    lines = [line for line in result.stdout.splitlines() if line.startswith(("PASS", "FAIL"))]
    parsed = [STAGE_LINE.match(line) for line in lines]
    assert all(parsed), lines
    assert [match.group(2) for match in parsed] == STAGES, report[-3000:]  # one line per stage, in order
    assert [match.group(1) for match in parsed] == ["PASS"] * len(STAGES), report[-3000:]
    assert result.returncode == 0, report[-3000:]
    for kind in ("container", "volume", "network"):  # it tore down what it started
        assert docker_ids(kind, project) == "", kind


def test_e2e_collection_has_at_least_25_assertions():
    document = collection()
    requests = requests_of(document)
    text = scripts_of(document) + "\n".join(scripts_of(request) for request in requests)
    assert len(re.findall(r"pm\.test\(", text)) >= 25
    # the whole journey, in order
    names = " | ".join(request["name"].lower() for request in requests)
    steps = ["register", "log in", "create", "list", "filter", "update", "complete", "export", "poll",
             "download", "refresh", "log out"]  # fmt: skip
    positions = [names.index(step) for step in steps]
    assert positions == sorted(positions), names
    # a new account every run, so a second run against the same database passes
    registrations = [r for r in requests if r["request"]["method"] == "POST" and "register" in r["name"].lower()]
    assert registrations and all("{{run_id}}" in r["request"]["body"]["raw"] for r in registrations)


@pytest.mark.parametrize("case, status", NEGATIVE_CASES.items())
def test_e2e_collection_covers_the_negative_case(case, status):
    matching = [r for r in requests_of(collection()) if case in r["name"].lower()]
    assert matching, case
    for request in matching:
        script = scripts_of(request)
        assert f"to.have.status({status})" in script, (request["name"], status)
        if status in {"404", "422", "401"}:
            assert "application/problem+json" in script, request["name"]


def test_e2e_environment_reaches_the_api_by_its_service_name():
    path = lab_dir(LAB) / "e2e" / "docker.postman_environment.json"
    values = {item["key"]: item["value"] for item in json.loads(path.read_text(encoding="utf-8"))["values"]}
    assert values["baseUrl"] == "http://api:8000/api/v1"
    assert "localhost" not in path.read_text(encoding="utf-8")


def test_e2e_service_is_a_pinned_newman_in_its_own_profile():
    compose = yaml.safe_load((lab_dir(LAB) / "compose.yaml").read_text(encoding="utf-8"))["services"]
    e2e = compose["e2e"]
    assert re.fullmatch(r"postman/newman:\d+\.\d+\.\d+(-alpine)?", e2e["image"]), e2e["image"]  # never latest
    assert e2e["profiles"] == ["e2e"]
    assert e2e["depends_on"]["api"] == {"condition": "service_healthy"}
    assert "ports" not in e2e  # it reaches the API over the compose network, nothing is published
    assert all(volume.endswith(":ro") for volume in e2e["volumes"])
    assert "--env-var" not in " ".join(e2e["command"])  # nothing secret on a command line
    rules = (lab_dir(LAB) / ".dockerignore").read_text(encoding="utf-8")
    assert "!e2e" not in rules and "!scripts/validate" not in rules  # nothing new rides into the image


def test_validate_script_uses_only_the_standard_library():
    source = (lab_dir(LAB) / "scripts" / "validate.py").read_text(encoding="utf-8")
    imported = set(re.findall(r"^(?:import|from) (\w+)", source, re.MULTILINE))
    assert imported <= set(sys.stdlib_module_names), imported - set(sys.stdlib_module_names)
    for needed in ("KeyboardInterrupt", "SIGTERM", "--remove-orphans", "--profile", "COMPOSE_PROJECT_NAME", "VALIDATE_PROJECT_NAME", '"-p"'):
        assert needed in source, needed
    # every Docker command goes through `docker compose -p <its own project>`: nothing else is ever removed
    assert "--rmi" not in source and "prune" not in source
    assert '"docker", "rm"' not in source and '"volume"' not in source and '"network"' not in source


def test_security_checklist_has_no_open_rows():
    folder = lab_dir(LAB)
    rows = checklist_rows()
    assert [row[0].split(":")[0] for row in rows] == [f"API{n}" for n in range(1, 11)]
    for risk, status, code, tests, _how in (row[:5] for row in rows):
        assert status.lower() in CHECKLIST_STATUSES, (risk, status)
        paths = re.findall(r"`([^`]+)`", code)
        assert paths, (risk, "names no code")
        assert all((folder / path).is_file() for path in paths), (risk, paths)
        test_ids = re.findall(r"`([^`]+)`", tests)
        assert test_ids, (risk, "names no test")
        for test_id in test_ids:
            path, _, name = test_id.partition("::")
            source = (folder / path).read_text(encoding="utf-8")
            assert re.search(rf"^\s*(async )?def {re.escape(name)}\(", source, re.MULTILINE), test_id
    text = (folder / "SECURITY-CHECKLIST.md").read_text(encoding="utf-8").lower()
    assert "not yet" not in text and "todo" not in text and "| open" not in text
    assert not (folder / "owasp-api-top10.md").exists()  # the checklist replaces lab 12's table


def test_final_readme_has_one_command_start():
    folder = lab_dir(LAB)
    readme = (folder / "README.md").read_text(encoding="utf-8")
    start = readme.split("## Start it")[1].split("\n## ")[0]
    blocks = re.findall(r"```[a-z]*\n(.*?)```", start, re.DOTALL)
    assert blocks[0].strip() == "docker compose up -d --build --wait", blocks[0]
    for needed in (
        "alice@example.com", "bob@example.com", "admin@example.com", "Password123!",
        "python scripts/validate.py", "docker compose --profile e2e run --rm e2e",
        "docker compose run --rm --no-deps loadtest", "uv run pytest", "deploy/README.md",
        "SECURITY-CHECKLIST.md", "docker compose down -v",
    ):  # fmt: skip
        assert needed in readme, needed
    compose = yaml.safe_load((folder / "compose.yaml").read_text(encoding="utf-8"))["services"]
    assert compose["api"]["environment"]["SEED_DEMO_DATA"] == "${SEED_DEMO_DATA:-true}"  # local compose only
    assert "SEED_DEMO_DATA" not in (folder / "render.yaml").read_text(encoding="utf-8")
    assert "SEED_DEMO_DATA" not in (folder / "Dockerfile").read_text(encoding="utf-8")  # off in the image


def test_seeded_login_works(api, lab_env):
    headers = auth_headers(api, "alice@example.com", "Password123!")  # the stack seeded itself at start
    page = api.get(TASKS, headers=headers).json()
    assert page["total"] == 5 and all(task["owner_id"] == page["items"][0]["owner_id"] for task in page["items"])
    assert api.get("/api/v1/health").json() == {"status": "ok"}
    for email in ("bob@example.com", "admin@example.com"):
        assert api.post("/api/v1/auth/login", data={"username": email, "password": "Password123!"}).status_code == 200
    wrong = api.post("/api/v1/auth/login", data={"username": "alice@example.com", "password": "Wrong123!"})
    assert wrong.status_code == 401 and wrong.headers["content-type"].startswith("application/problem+json")


def test_the_contract_is_unchanged_and_nothing_is_pending():
    folder = lab_dir(LAB)
    contract = yaml.safe_load((folder / "contract" / "openapi.yaml").read_text(encoding="utf-8"))
    assert contract["info"]["version"] == "1.1.0"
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


def test_the_app_is_still_started_without_proxy_headers_and_without_demo_data_in_the_image():
    folder = lab_dir(LAB)
    with open(folder / "lab.toml", "rb") as file:
        config = tomllib.load(file)["check"]
    assert config["mode"] == "compose" and config["health"] == "/api/v1/health"
    start = (folder / "scripts" / "start.sh").read_text(encoding="utf-8")
    assert "--no-proxy-headers" in start
    assert 'if [ "$SEED_DEMO_DATA" = "true" ]; then' in start and "python -m app.seed" in start
    compose = yaml.safe_load((folder / "compose.yaml").read_text(encoding="utf-8"))["services"]
    assert all(
        port.startswith("127.0.0.1:") for service in compose.values() for port in service.get("ports", [])
    )  # loopback only
