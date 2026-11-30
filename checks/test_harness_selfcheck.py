"""The harness itself: free ports, .env from .env.example, starter overlay, process stopped on exit."""

import json
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest

import harness

SERVER = '''\
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = Path(self.path.removeprefix("/file/"))
        if self.path.startswith("/env/"):
            value = os.environ.get(self.path.removeprefix("/env/"), "")
            self.send_response(200)
            self.end_headers()
            self.wfile.write(value.encode())
            return
        found = self.path == "/health" or (self.path.startswith("/file/") and path.is_file())
        body = b"ok" if self.path == "/health" else path.read_bytes() if found else b""
        self.send_response(200 if found else 404)
        self.end_headers()
        self.wfile.write(body)

HTTPServer(("127.0.0.1", int(os.environ["API_PORT"])), Handler).serve_forever()
'''

LAB_TOML = '''\
[check]
mode = "script"
command = ["python", "server.py"]
health = "/health"
'''


def make_lab(folder: Path) -> Path:
    folder.mkdir()
    (folder / "lab.toml").write_text(LAB_TOML, encoding="utf-8")
    (folder / "server.py").write_text(SERVER, encoding="utf-8")
    (folder / ".env.example").write_text("API_PORT=8000\nSECRET_KEY=not-a-real-secret\n", encoding="utf-8")
    return folder


@pytest.fixture
def fake_labs(tmp_path, monkeypatch):
    labs = {
        98: make_lab(tmp_path / "lab-98-base"),
        99: make_lab(tmp_path / "lab-99-selfcheck"),
    }

    def fake_lab_dir(n: int) -> Path:
        if n not in labs:
            raise LookupError(n)
        return labs[n]

    monkeypatch.setattr(harness, "lab_dir", fake_lab_dir)
    return labs


def test_running_lab_starts_a_script_lab_on_a_free_port(fake_labs):
    with harness.running_lab(99) as url:
        assert httpx.get(url + "/health").status_code == 200
        assert not url.endswith(":8000")
    with pytest.raises(httpx.TransportError):
        httpx.get(url + "/health", timeout=2)


def test_running_lab_copies_env_example(fake_labs):
    with harness.running_lab(99) as url:
        response = httpx.get(url + "/file/.env")
    assert response.status_code == 200
    assert response.content == (fake_labs[99] / ".env.example").read_bytes()


def test_running_lab_overlays_starter_without_copying_it(fake_labs):
    starter = fake_labs[99] / "starter"
    starter.mkdir()
    (starter / "extra.txt").write_text("prepared", encoding="utf-8")
    with harness.running_lab(98, overlay_starter_of=99) as url:
        assert httpx.get(url + "/file/extra.txt").text == "prepared"
    with harness.running_lab(99) as url:
        assert httpx.get(url + "/file/starter/extra.txt").status_code == 404


def test_env_argument_reaches_the_lab_process(fake_labs):
    with harness.running_lab(99, env={"SELFCHECK_VALUE": "from-the-check"}) as url:
        assert httpx.get(url + "/env/SELFCHECK_VALUE").text == "from-the-check"
    result = harness.run_in_lab(
        99, ["python", "-c", "import os; print(os.environ['SELFCHECK_VALUE'])"],
        with_services=False, env={"SELFCHECK_VALUE": "from-the-check"},
    )
    assert result.stdout.strip() == "from-the-check"


def test_free_port_environment_gives_each_service_its_own_port():
    ports = harness.free_port_environment()
    assert set(ports) == {"API_PORT", "DB_PORT", "REDIS_PORT", "NOTIFY_PORT"}
    assert len(set(ports.values())) == 4
    assert all(1024 <= int(port) <= 65535 for port in ports.values())


def test_lab_runs_on_the_ports_a_check_chose(fake_labs):
    chosen = harness.free_port_environment()
    with harness.running_lab(99, env=chosen) as url:
        assert url == f"http://127.0.0.1:{chosen['API_PORT']}"
        assert httpx.get(url + "/env/DB_PORT").text == chosen["DB_PORT"]


# Compose mode, with a tiny service from the Python image the labs already use.
COMPOSE_IMAGE = "python:3.13.3-slim-bookworm"
HEALTH_PROBE = "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/')"
SERVE = "import http.server as h; h.HTTPServer(('0.0.0.0', 8000), h.SimpleHTTPRequestHandler).serve_forever()"
CRASH = "print('boom-marker-from-the-container'); raise SystemExit(3)"
needs_docker = pytest.mark.skipif(shutil.which("docker") is None, reason="Docker is not installed")


def make_compose_lab(folder: Path, program: str) -> Path:
    folder.mkdir()
    (folder / "lab.toml").write_text('[check]\nmode = "compose"\nhealth = "/"\n', encoding="utf-8")
    compose = {
        "services": {
            "api": {
                "image": COMPOSE_IMAGE,
                "command": ["python", "-c", program],
                "ports": ["127.0.0.1:${API_PORT}:8000"],
                "healthcheck": {
                    "test": ["CMD", "python", "-c", HEALTH_PROBE],
                    "interval": "1s",
                    "timeout": "3s",
                    "retries": 30,
                },
            }
        }
    }
    (folder / "compose.yaml").write_text(json.dumps(compose), encoding="utf-8")
    return folder


def containers_of(project: str) -> str:
    return subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={project}"],
        capture_output=True, text=True,
    ).stdout.strip()


@needs_docker
def test_compose_mode_starts_the_stack_waits_for_health_and_removes_it(tmp_path, monkeypatch):
    lab = make_compose_lab(tmp_path / "lab-97-compose", SERVE)
    monkeypatch.setattr(harness, "lab_dir", lambda n: lab)
    with harness.running_lab(97, env={"COMPOSE_PROJECT_NAME": "check-lab97-ok"}) as url:
        assert httpx.get(url + "/", trust_env=False).status_code == 200
        assert containers_of("check-lab97-ok")
    assert containers_of("check-lab97-ok") == ""


@needs_docker
def test_compose_mode_failure_shows_the_container_logs(tmp_path, monkeypatch):
    lab = make_compose_lab(tmp_path / "lab-97-compose", CRASH)
    monkeypatch.setattr(harness, "lab_dir", lambda n: lab)
    with pytest.raises(RuntimeError, match="boom-marker-from-the-container"):
        with harness.running_lab(97, env={"COMPOSE_PROJECT_NAME": "check-lab97-bad"}):
            pass
    assert containers_of("check-lab97-bad") == ""


@needs_docker
def test_run_in_lab_removes_a_stack_the_command_itself_started(tmp_path, monkeypatch):
    """Lab 20's validate script starts its own stack: the harness must still remove it, as a safety net."""
    lab = make_compose_lab(tmp_path / "lab-97-compose", SERVE)
    monkeypatch.setattr(harness, "lab_dir", lambda n: lab)
    result = harness.run_in_lab(
        97,
        ["docker", "compose", "up", "-d", "--wait"],
        with_services=False,
        env={"COMPOSE_PROJECT_NAME": "check-lab97-left"},
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert containers_of("check-lab97-left") == ""


def test_compose_down_does_not_call_docker_when_it_is_not_installed(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(harness.shutil, "which", lambda *args, **kwargs: None)
    monkeypatch.setattr(harness.subprocess, "run", lambda *args, **kwargs: calls.append(args))
    harness._compose_down(tmp_path, {"PATH": ""})
    assert calls == []
