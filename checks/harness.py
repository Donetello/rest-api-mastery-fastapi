"""Start a lab folder from a clean temporary copy on free ports, as its lab.toml describes.

Every check works on a throwaway copy, so a lab folder is never modified by its check,
and two checks never share ports or Docker Compose projects.
"""

import os
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
import uuid
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path

import httpx

REPO = Path(__file__).resolve().parent.parent
LABS = REPO / "labs"
PORT_VARIABLES = ("API_PORT", "DB_PORT", "REDIS_PORT", "NOTIFY_PORT")
SKIPPED_WHEN_COPYING = shutil.ignore_patterns(".venv", "__pycache__", "starter")
HEALTH_TIMEOUT_SECONDS = 90
COMMAND_TIMEOUT_SECONDS = 900


def lab_dir(n: int) -> Path:
    """Return labs/lab-NN-*; raise LookupError if that lab does not exist."""
    matches = [path for path in LABS.glob(f"lab-{n:02d}-*") if path.is_dir()]
    if not matches:
        raise LookupError(f"no folder labs/lab-{n:02d}-*")
    return matches[0]


def existing_labs() -> list[int]:
    if not LABS.is_dir():
        return []
    numbers = []
    for path in LABS.iterdir():
        match = re.fullmatch(r"lab-(\d\d)-.+", path.name)
        if match and path.is_dir():
            numbers.append(int(match.group(1)))
    return sorted(numbers)


def load_check_config(folder: Path) -> dict:
    with open(folder / "lab.toml", "rb") as file:
        config = tomllib.load(file)["check"]
    config.setdefault("services", [])
    config.setdefault("migrate", False)
    config.setdefault("health", "/health")
    config.setdefault("uvicorn_args", [])  # extra uvicorn options, for example ["--no-proxy-headers"]
    return config


@contextmanager
def running_lab(
    n: int, *, overlay_starter_of: int | None = None, env: dict[str, str] | None = None
) -> Iterator[str]:
    """Start lab n from a temp copy and yield its base URL, e.g. http://127.0.0.1:53124.

    `env` adds or overrides environment variables for the lab's process.
    """
    with ExitStack() as stack:
        folder, env = stack.enter_context(_lab_copy(n, overlay_starter_of, env))
        config = load_check_config(folder)
        mode = config["mode"]
        process = None
        if (folder / "compose.yaml").is_file():
            stack.callback(_compose_down, folder, env)
        if mode == "script":
            process = stack.enter_context(_background_process(config["command"], folder, env))
        elif mode == "uvicorn":
            _prepare_services(folder, env, config)
            command = ["uv", "run", "uvicorn", "app.main:app", "--port", env["API_PORT"]]
            command += config["uvicorn_args"]
            process = stack.enter_context(_background_process(command, folder, env))
        elif mode == "compose":
            _start_compose_stack(folder, env)
        else:
            raise ValueError(f"unknown check mode {mode!r} in lab.toml")
        url = f"http://127.0.0.1:{env['API_PORT']}"
        try:
            _wait_for_health(url + config["health"], folder, process)
        except RuntimeError as error:
            if mode == "compose":
                raise RuntimeError(f"{error}\n{_compose_logs(folder, env)}") from None
            raise
        yield url


def run_in_lab(
    n: int, args: list[str], *, with_services: bool = True, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    """Run a command (for example the lab's own pytest suite) in a fresh temp copy of lab n.

    With with_services=True and a compose.yaml present, the services listed in lab.toml
    are started first (and migrations applied if migrate = true), and removed afterwards.
    `env` adds or overrides environment variables for the command.
    """
    with ExitStack() as stack:
        folder, env = stack.enter_context(_lab_copy(n, None, env))
        if (folder / "compose.yaml").is_file():
            # Always: a command may start a stack of its own (lab 20's validate.py), and a crash must not leave it.
            stack.callback(_compose_down, folder, env)
            if with_services:
                _prepare_services(folder, env, load_check_config(folder))
        return subprocess.run(
            _resolve(args, env),
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT_SECONDS,
        )


@contextmanager
def _lab_copy(
    n: int, overlay_starter_of: int | None, extra_env: dict[str, str] | None
) -> Iterator[tuple[Path, dict[str, str]]]:
    """Copy lab n (plus another lab's starter/ on top) to a temp dir; yield it and its env."""
    temp_root = Path(tempfile.mkdtemp(prefix=f"lab{n:02d}-"))
    try:
        folder = temp_root / "lab"
        shutil.copytree(lab_dir(n), folder, ignore=SKIPPED_WHEN_COPYING)
        if overlay_starter_of is not None:
            starter = lab_dir(overlay_starter_of) / "starter"
            shutil.copytree(starter, folder, dirs_exist_ok=True, ignore=SKIPPED_WHEN_COPYING)
        if (folder / ".env.example").is_file():
            shutil.copyfile(folder / ".env.example", folder / ".env")
        yield folder, {**_lab_environment(n), **(extra_env or {})}
    finally:
        _remove_tree(temp_root)


def _lab_environment(n: int) -> dict[str, str]:
    env = dict(os.environ)
    env.pop("VIRTUAL_ENV", None)  # the checks' own venv must not leak into the lab's `uv run`
    env.update(free_port_environment())
    env["COMPOSE_PROJECT_NAME"] = f"check-lab{n:02d}-{uuid.uuid4().hex[:8]}"
    env["PYTHONUNBUFFERED"] = "1"
    return env


def free_port_environment() -> dict[str, str]:
    """Return a free host port for each of API_PORT, DB_PORT, REDIS_PORT and NOTIFY_PORT."""
    ports = _free_ports(len(PORT_VARIABLES))
    return {name: str(port) for name, port in zip(PORT_VARIABLES, ports)}


def _free_ports(count: int) -> list[int]:
    sockets = []
    try:
        for _ in range(count):
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.bind(("127.0.0.1", 0))
            sockets.append(sock)
        return [sock.getsockname()[1] for sock in sockets]
    finally:
        for sock in sockets:
            sock.close()


def _resolve(command: list[str], env: dict[str, str]) -> list[str]:
    """Find the executable on the lab's PATH (Windows does not search the child's PATH itself)."""
    if command[0] == "uv" and env.get("UV"):
        return [env["UV"], *command[1:]]  # `uv run` tells its children where uv is
    found = shutil.which(command[0], path=env.get("PATH"))
    return [found or command[0], *command[1:]]


def _run(command: list[str], folder: Path, env: dict[str, str]) -> None:
    result = subprocess.run(
        _resolve(command, env),
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=COMMAND_TIMEOUT_SECONDS,
    )
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(command)} failed:\n{result.stdout}\n{result.stderr}")


def _prepare_services(folder: Path, env: dict[str, str], config: dict) -> None:
    if config["services"]:
        _run(["docker", "compose", "up", "-d", "--wait", *config["services"]], folder, env)
    if config["migrate"]:
        _run(["uv", "run", "alembic", "upgrade", "head"], folder, env)


def _start_compose_stack(folder: Path, env: dict[str, str]) -> None:
    """Build and start every service and wait until each is healthy; show the logs if one is not.

    Compose mode does not honour `migrate = true`: the container applies its own migrations.
    """
    try:
        _run(["docker", "compose", "up", "-d", "--build", "--wait"], folder, env)
    except RuntimeError as error:
        raise RuntimeError(f"{error}\n{_compose_logs(folder, env)}") from None


def _compose_logs(folder: Path, env: dict[str, str]) -> str:
    result = subprocess.run(
        _resolve(["docker", "compose", "logs", "--no-color", "--tail", "40"], env),
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    return f"--- container logs ---\n{result.stdout[-4000:]}{result.stderr[-1000:]}"


def _compose_down(folder: Path, env: dict[str, str]) -> None:
    if shutil.which("docker", path=env.get("PATH")) is None:
        return  # no Docker here (a pure-Python check on a machine without it): nothing to remove
    subprocess.run(
        _resolve(["docker", "compose", "down", "-v", "--remove-orphans", "--rmi", "local"], env),
        cwd=folder,
        env=env,
        capture_output=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
    )


@contextmanager
def _background_process(
    command: list[str], folder: Path, env: dict[str, str]
) -> Iterator[subprocess.Popen]:
    log = open(folder.parent / "process.log", "wb")
    if sys.platform == "win32":
        group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    else:
        group = {"start_new_session": True}
    process = subprocess.Popen(
        _resolve(command, env), cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT, **group
    )
    try:
        yield process
    finally:
        _stop_process_tree(process)
        log.close()


def _stop_process_tree(process: subprocess.Popen) -> None:
    """Stop the process and its children (`uv run` starts uvicorn as a child process)."""
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=10)


def _wait_for_health(url: str, folder: Path, process: subprocess.Popen | None) -> None:
    deadline = time.monotonic() + HEALTH_TIMEOUT_SECONDS
    last_problem = "no response"
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            last_problem = f"process exited with code {process.returncode}"
            break
        try:
            response = httpx.get(url, timeout=2, trust_env=False)
            if response.status_code == 200:
                return
            last_problem = f"status {response.status_code}"
        except httpx.TransportError as error:
            last_problem = repr(error)
        time.sleep(0.5)
    log = folder.parent / "process.log"
    output = log.read_text(encoding="utf-8", errors="replace")[-4000:] if log.is_file() else ""
    raise RuntimeError(f"{url} did not become healthy ({last_problem})\n{output}")


def _remove_tree(path: Path) -> None:
    """Delete a temp dir, retrying while Windows still holds file locks from stopped processes."""

    def make_writable_and_retry(function, failed_path, _error):
        os.chmod(failed_path, stat.S_IWRITE)
        function(failed_path)

    for _ in range(20):
        try:
            shutil.rmtree(path, onexc=make_writable_and_retry)
            return
        except OSError:
            time.sleep(0.5)
    shutil.rmtree(path, ignore_errors=True)
