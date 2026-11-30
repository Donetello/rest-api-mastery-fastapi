"""Lab 18: the API runs in a container. `docker compose up -d --build --wait` starts the whole stack with the
migrations applied; the image is multi-stage and holds only the application (no .env, tests, starter or dev
tools), runs as a fixed non-root user and exports still work in it. A CI workflow (for the student's own
repository) lints, tests and builds, and publishes only from main; a Render Blueprint is ready to deploy but
nothing is deployed. The lab's own suite still passes on the host."""

import re
import subprocess
import time
import uuid

import pytest
import yaml

from harness import REPO, free_port_environment, lab_dir, run_in_lab
from helpers import auth_headers, register

LAB = 18


@pytest.fixture(scope="module")
def lab_env() -> dict[str, str]:
    """Ports for the lab, and a Compose project name the check can use to find the containers."""
    return {**free_port_environment(), "COMPOSE_PROJECT_NAME": f"check-lab18-{uuid.uuid4().hex[:8]}"}


def container(lab_env: dict[str, str], service: str) -> str:
    found = subprocess.run(
        [
            "docker", "ps", "-q",
            "--filter", f"label=com.docker.compose.project={lab_env['COMPOSE_PROJECT_NAME']}",
            "--filter", f"label=com.docker.compose.service={service}",
        ],  # fmt: skip
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert len(found) == 1, (service, found)
    return found[0]


def run_in(container_id: str, *command: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "exec", container_id, *command], capture_output=True, text=True, timeout=60
    )


def workflow() -> dict:
    text = (lab_dir(LAB) / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def test_stack_starts_and_health_is_ok(api, lab_env):
    assert api.get("/api/v1/health").json() == {"status": "ok"}
    status = subprocess.run(
        ["docker", "inspect", "--format", "{{.State.Health.Status}}", container(lab_env, "api")],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip
    assert status == "healthy"
    assert api.get("/openapi.json").json()["info"]["version"] == "1.1.0"


def test_migrations_applied_on_start(api, lab_env):
    sources = (lab_dir(LAB) / "migrations" / "versions").glob("*.py")
    heads = {
        match.group(1)
        for source in sources
        if (match := re.search(r"^revision\b.*= ['\"](\w+)['\"]", source.read_text(encoding="utf-8"), re.M))
    }
    database = run_in(
        container(lab_env, "db"), "psql", "-U", "taskapi", "-d", "taskapi", "-tAc",
        "select version_num from alembic_version",
    )  # fmt: skip
    assert database.stdout.strip() == max(heads), (database.stdout, heads)
    register(api, f"container-{uuid.uuid4().hex[:8]}@example.com")  # the tables are there


def test_container_runs_as_non_root(lab_env):
    api_container = container(lab_env, "api")
    user = run_in(api_container, "id", "-u")
    assert user.returncode == 0 and user.stdout.strip() == "10001"
    process = run_in(api_container, "sh", "-c", "grep ^Uid /proc/1/status")
    assert process.stdout.split()[1] == "10001"  # uvicorn, pid 1 after the script's exec, is not root


def test_image_has_no_env_file_or_tests(lab_env):
    api_container = container(lab_env, "api")
    listing = run_in(api_container, "ls", "-A", "/srv").stdout.split()
    assert sorted(listing) == ["alembic.ini", "app", "exports", "migrations", "outbox", "scripts"], listing
    assert run_in(api_container, "ls", "-A", "/srv/scripts").stdout.split() == ["start.sh"]
    for tool in ("uv", "ruff", "pytest"):
        assert run_in(api_container, "sh", "-c", f"command -v {tool}").returncode != 0, tool
    assert run_in(api_container, "python", "-c", "import pytest").returncode != 0
    assert run_in(api_container, "python", "-c", "import respx").returncode != 0
    assert run_in(api_container, "python", "-c", "import fastapi, asyncpg, alembic").returncode == 0


def demo_status_in_image(image: str, *environment: str) -> str:
    """The status of the unauthenticated `/demo` route in the image's own app, started with only the
    variables given (the app is called in-process; no lifespan, so no database is needed)."""
    code = (
        "from fastapi.testclient import TestClient; from app.main import app; "
        "print(TestClient(app).get('/api/v1/demo/slow/async').status_code)"
    )
    command = ["docker", "run", "--rm", "-e", "SECRET_KEY=" + "x" * 40]
    for variable in environment:
        command += ["-e", variable]
    done = subprocess.run([*command, image, "python", "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def test_image_defaults_to_production_so_demo_routes_are_absent(api, lab_env):
    image = subprocess.run(
        ["docker", "inspect", "--format", "{{.Image}}", container(lab_env, "api")],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip
    # No ENVIRONMENT given to `docker run`: whatever the image itself defaults to.
    assert demo_status_in_image(image) == "404"
    # The check can tell the difference: asked for local, the same image mounts the unauthenticated routes.
    assert demo_status_in_image(image, "ENVIRONMENT=local") == "200"


def test_exports_work_in_the_container(api):
    email = f"export-{uuid.uuid4().hex[:8]}@example.com"
    register(api, email)
    headers = auth_headers(api, email)
    for title in ("First task", "Second task"):
        assert api.post("/api/v1/tasks", json={"title": title}, headers=headers).status_code == 201

    created = api.post("/api/v1/tasks/exports", headers=headers)
    assert created.status_code == 202, created.text
    location = created.headers["location"]
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        state = api.get(location, headers=headers).json()
        if state["status"] in ("done", "failed"):
            break
        time.sleep(0.3)
    assert state["status"] == "done", state  # the non-root user could write the file

    download = api.get(f"{location}/download", headers=headers)
    assert download.status_code == 200
    assert "First task" in download.text and "Second task" in download.text


def test_compose_publishes_on_loopback_and_uses_service_names(lab_env):
    raw = (lab_dir(LAB) / "compose.yaml").read_text(encoding="utf-8")
    api = yaml.safe_load(raw)["services"]["api"]
    assert api["ports"] == ["127.0.0.1:${API_PORT:-8000}:8000"]
    ready = {"condition": "service_healthy"}
    assert api["depends_on"] == {"db": ready, "notify": ready}
    assert api["environment"]["DATABASE_URL"].endswith("@db:5432/taskapi")
    assert api["environment"]["NOTIFY_BASE_URL"] == "http://notify:8000"
    assert "healthcheck" in api and "SECRET_KEY: ${SECRET_KEY:-" in raw
    inside = run_in(container(lab_env, "api"), "printenv", "NOTIFY_BASE_URL")
    assert inside.stdout.strip() == "http://notify:8000"


def test_the_dockerfile_is_multi_stage_pinned_and_checks_its_own_health():
    text = (lab_dir(LAB) / "Dockerfile").read_text(encoding="utf-8")
    bases = re.findall(r"^FROM (\S+)", text, re.MULTILINE)
    assert len(bases) == 2 and re.search(r"^FROM \S+ AS build$", text, re.MULTILINE)
    assert all(":" in base and "latest" not in base for base in bases), bases
    assert "uv sync --locked --no-dev" in text
    assert "COPY --from=build /opt/venv /opt/venv" in text
    assert re.search(r"^USER 10001$", text, re.MULTILINE)
    assert re.search(r"^HEALTHCHECK .*\\\n\s+CMD \[\"python\", \"-c\", .*api/v1/health", text, re.MULTILINE)
    assert re.search(r"^COPY --chmod=0755 scripts/start\.sh", text, re.MULTILINE)  # executable on any host


def test_dockerignore_keeps_everything_but_the_application_out_of_the_image():
    lines = (lab_dir(LAB) / ".dockerignore").read_text(encoding="utf-8").splitlines()
    rules = [line for line in lines if line and not line.startswith("#")]
    assert rules[0] == "*"  # excluded unless let back in, so .env, tests/ and starter/ cannot get in
    allowed = {rule.removeprefix("!") for rule in rules if rule.startswith("!")}
    assert allowed == {"pyproject.toml", "uv.lock", "alembic.ini", "migrations/", "app/", "scripts/start.sh"}


def test_start_script_has_lf_endings():
    script = (lab_dir(LAB) / "scripts" / "start.sh").read_bytes()
    assert b"\r" not in script and script.startswith(b"#!/bin/sh\n")
    text = script.decode()
    assert text.index("alembic upgrade head") < text.index("exec uvicorn")
    assert "--host 0.0.0.0 --port 8000 --no-proxy-headers" in text


def test_lab_ci_workflow_is_valid():
    ci = workflow()
    jobs = ci["jobs"]
    assert {"lint", "test", "build"} <= set(jobs)
    assert ci["permissions"] == {"contents": "read"}
    assert set(jobs["build"]["needs"]) == {"lint", "test"}  # a failing job stops the build
    assert "needs" not in jobs["lint"] and "needs" not in jobs["test"]
    assert jobs["build"]["permissions"] == {"contents": "read", "packages": "write"}
    assert all("permissions" not in jobs[name] for name in ("lint", "test"))
    assert jobs["test"]["services"]["postgres"]["image"] == "postgres:18"
    text = (lab_dir(LAB) / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for command in ("ruff check", "ruff format --check", "uv run pytest", "scripts.contract_check", "uv sync --locked"):
        assert command in text, command
    assert "ghcr.io/${{ github.repository }}" in text and "secrets.GITHUB_TOKEN" in text
    assert "type=raw,value=latest,enable={{is_default_branch}}" in text
    assert "cache-from: type=gha" in text
    push = next(s for s in jobs["build"]["steps"] if s.get("uses", "").startswith("docker/build-push-action"))
    assert push["with"]["push"] == "${{ github.event_name == 'push' && github.ref == 'refs/heads/main' }}"
    triggers = ci.get("on", ci.get(True))  # YAML 1.1 reads the key `on` as the boolean True
    assert triggers["push"]["branches"] == ["main"] and "pull_request" in triggers
    for step in (s for job in jobs.values() for s in job["steps"] if "uses" in s):
        assert re.search(r"@v\d+(\.\d+\.\d+)?$", step["uses"]), step["uses"]  # a version, never a branch


def test_the_repository_own_workflow_does_not_publish_anything():
    text = (REPO / ".github" / "workflows" / "checks.yml").read_text(encoding="utf-8")
    for forbidden in ("packages: write", "docker/login-action", "ghcr.io", "push: true", "docker push"):
        assert forbidden not in text, forbidden


def test_render_blueprint_parses():
    blueprint = yaml.safe_load((lab_dir(LAB) / "render.yaml").read_text(encoding="utf-8"))
    (service,) = blueprint["services"]
    assert service["type"] == "web" and service["runtime"] == "image"
    assert service["image"]["url"].startswith("ghcr.io/")
    assert service["healthCheckPath"] == "/api/v1/health"
    variables = {item["key"]: item for item in service["envVars"]}
    assert variables["ENVIRONMENT"]["value"] == "production"
    assert variables["SECRET_KEY"] == {"key": "SECRET_KEY", "generateValue": True}
    database = variables["DATABASE_URL"]["fromDatabase"]
    assert database["property"] == "connectionString"
    assert database["name"] == blueprint["databases"][0]["name"]
    assert variables["NOTIFY_BASE_URL"]["sync"] is False
    with_literal_value = [key for key, item in variables.items() if "value" in item]
    assert with_literal_value == ["ENVIRONMENT"]  # no secret, and no URL, is written in the file


def test_deploy_guide_covers_the_decisions():
    text = (lab_dir(LAB) / "deploy" / "README.md").read_text(encoding="utf-8")
    for needed in ("render.yaml", "postgresql+asyncpg", "ENVIRONMENT=production", "SECRET_KEY",
                   "--forwarded-allow-ips", "CORS_ORIGINS", "NOTIFY_BASE_URL", "Fly.io", "AWS",
                   "/api/v1/health"):  # fmt: skip
        assert needed in text, needed


def test_readme_says_github_does_not_run_the_workflow_from_the_lab_folder():
    text = (lab_dir(LAB) / "README.md").read_text(encoding="utf-8")
    assert "never runs" in text and "repository root" in text
    assert "docker compose up -d --build --wait" in text
    assert "docker compose exec api python -m app.seed" in text
    assert "docker compose up -d --wait db notify" in text


def test_lab_suite_passes_on_the_host():
    result = run_in_lab(LAB, ["uv", "run", "pytest", "-q"])
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-2000:]
    assert re.search(r"\d+ passed", result.stdout), result.stdout[-1000:]
    assert "Required test coverage of 85% reached" in result.stdout


def test_contract_check_and_lint_pass():
    contract = run_in_lab(
        LAB,
        ["uv", "run", "python", "-m", "scripts.contract_check", "contract/openapi.yaml", "openapi.json"],
        with_services=False,
    )
    assert contract.returncode == 0 and "OK" in contract.stdout, contract.stdout[-2000:]
    for command in (["ruff", "check", "."], ["ruff", "format", "--check", "."]):
        lint = run_in_lab(LAB, ["uv", "run", *command], with_services=False)
        assert lint.returncode == 0, lint.stdout[-2000:] + lint.stderr[-2000:]


def test_the_documented_image_tag_is_the_one_the_workflow_produces():
    text = (lab_dir(LAB) / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    (rule,) = re.findall(r"^\s*(type=sha\S*)$", text, re.MULTILINE)
    attributes = dict(part.split("=", 1) for part in rule.split(",")[1:])
    assert attributes.get("format") == "long"  # the whole commit SHA, as the guide says
    prefix = attributes.get("prefix", "sha-")  # docker/metadata-action's default prefix
    produced = f"{prefix}<commit sha>"
    for guide in ("deploy/README.md", "starter/deploy/README.md"):
        words = (lab_dir(LAB) / guide).read_text(encoding="utf-8")
        assert f"ghcr.io/owner/repo:{produced}" in words, guide
        assert "`latest` and `" + produced + "`" in words, guide
    assert workflow()["concurrency"]["cancel-in-progress"] == "${{ github.ref != 'refs/heads/main' }}"
