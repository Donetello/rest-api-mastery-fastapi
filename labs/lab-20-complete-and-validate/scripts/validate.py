"""Prove the finished API from nothing: python scripts/validate.py

Seven stages, in this order, one PASS or FAIL line each:
  1. the stack comes up and is healthy      5. the Newman collection passes, in a container
  2. the demo users are seeded and sign in  6. ruff finds nothing
  3. the lab's own test suite passes        7. everything it started is removed
  4. the live API keeps the contract

A failed stage does not stop the others, so one run reports everything that is wrong. Exit code 0
only when every stage passed. The stack is removed however the run ends (Ctrl+C included).

It needs Docker, and uv for stages 3, 4 and 6; it imports nothing but the standard library. It uses
its own Compose project (VALIDATE_PROJECT_NAME, default task-api-validate; the COMPOSE_PROJECT_NAME
of your shell is ignored), so it never touches the stack you develop in. It publishes on the ports
of your .env, and refuses to start when one is taken: stop the stack that holds it first.
"""

import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
SEEDED_USER = ("alice@example.com", "Password123!")  # the seed's fake demo account


class StageFailed(Exception):
    """A stage did not prove what it should. The message says why, in a few lines."""


@dataclass
class Stage:
    name: str
    run: Callable[[], None]


def run(command: list[str], env: dict[str, str] | None = None) -> str:
    """Run a command in the lab folder; return its output, or raise StageFailed with its end."""
    try:
        done = subprocess.run(
            command, cwd=LAB, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", timeout=1800,
        )  # fmt: skip
    except FileNotFoundError:
        raise StageFailed(f"{command[0]} is not installed or not on PATH") from None
    if done.returncode != 0:  # one stream: the lines are in the order the command wrote them
        tail = "\n".join(done.stdout.strip().splitlines()[-15:])
        raise StageFailed(f"{' '.join(command[:4])} ... exited with {done.returncode}\n{tail}")
    return done.stdout


def uv(*arguments: str) -> str:
    return run(["uv", *arguments])


def setting(name: str, default: str) -> str:
    """A value from the environment, else .env, else the default: the order Compose itself uses."""
    if name in os.environ:
        return os.environ[name]
    env_file = LAB / ".env"
    for line in env_file.read_text(encoding="utf-8").splitlines() if env_file.is_file() else []:
        key, _, value = line.partition("=")
        if key.strip() == name:
            return value.strip()
    return default


def api_url(path: str) -> str:
    return f"http://127.0.0.1:{setting('API_PORT', '8000')}/{path}"


def fetch(path: str, data: dict[str, str] | None = None) -> bytes:
    body = urllib.parse.urlencode(data).encode() if data else None
    try:
        with urllib.request.urlopen(api_url(path), data=body, timeout=10) as answer:
            return answer.read()
    except OSError as error:  # URLError, HTTPError, timeouts
        raise StageFailed(f"{path}: {error}") from None


# Its own project, never yours: an empty or blank variable must not fall back to the folder name.
PROJECT = os.environ.get("VALIDATE_PROJECT_NAME", "").strip() or "task-api-validate"
# More room than the defaults (5 sign-ins a minute): this run signs in more often than a person.
LIMITS = {"RATE_LIMIT_LOGIN": "100", "RATE_LIMIT_API": "1000"}
STACK = {"up": False}  # true once stage 1 has the stack up: nothing else may touch another
PORTS = {"API_PORT": "8000", "DB_PORT": "5432", "REDIS_PORT": "6379", "NOTIFY_PORT": "8100"}


def compose(*arguments: str) -> str:
    """docker compose in this run's own project, always with the same settings."""
    # Never the COMPOSE_PROJECT_NAME of your shell: it names the stack you develop in.
    env = {name: value for name, value in os.environ.items() if name != "COMPOSE_PROJECT_NAME"}
    return run(["docker", "compose", "-p", PROJECT, *arguments], env={**env, **LIMITS})


def require_stack() -> None:
    if not STACK["up"]:
        raise StageFailed("stack not up")  # never test whatever else answers on these ports


def stack_up() -> None:
    for name, default in PORTS.items():
        port = int(setting(name, default))
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) == 0:  # somebody is listening already
                raise StageFailed(f"port {port} ({name}) is already in use")
    compose("up", "-d", "--build", "--wait")  # waits until every service reports healthy
    STACK["up"] = True


def tear_down() -> None:
    # This project only: its containers, network and volumes. --profile: the e2e service too.
    compose("--profile", "e2e", "down", "--volumes", "--remove-orphans")


def seed() -> None:
    require_stack()
    compose("exec", "-T", "api", "python", "-m", "app.seed")  # safe to run again: nothing doubles
    email, password = SEEDED_USER
    tokens = json.loads(fetch("api/v1/auth/login", {"username": email, "password": password}))
    if "access_token" not in tokens:
        raise StageFailed(f"{email} could not sign in")


def lab_tests() -> None:
    # The image holds the application only, no pytest. So the suite runs from this folder, the very
    # source the image was built from, against the Postgres and Redis of the stack that is up.
    require_stack()
    uv("run", "pytest", "-q", "--cov-report=")  # no coverage table: a failure stays readable


def contract_check() -> None:
    require_stack()
    with tempfile.TemporaryDirectory() as folder:
        document = Path(folder) / "openapi.json"
        document.write_bytes(fetch("openapi.json"))  # what the running container really serves
        checker = ["python", "-m", "scripts.contract_check"]
        report = uv("run", *checker, "contract/openapi.yaml", str(document))
    if any(line.startswith("pending") for line in report.splitlines()):
        raise StageFailed("operations are still pending:\n" + report)


def e2e_collection() -> None:
    require_stack()
    # Newman, in a container, exits non-zero on any failed assertion.
    compose("--profile", "e2e", "run", "--rm", "e2e")


def ruff() -> None:
    uv("run", "ruff", "check", ".")
    uv("run", "ruff", "format", "--check", ".")


def run_stages(stages: list[Stage]) -> list[str]:
    """Run every stage, print one PASS or FAIL line each; return the names of the failed ones."""
    failed = []
    for stage in stages:
        started = time.monotonic()
        reason = ""
        try:
            stage.run()
        except StageFailed as error:
            reason = str(error)
        except KeyboardInterrupt:
            print(f"FAIL  {stage.name}  (interrupted)", flush=True)
            raise
        except Exception as error:  # a crash in a stage fails that stage; the others still run
            reason = f"{type(error).__name__}: {error}"
        seconds = round(time.monotonic() - started)
        print(f"{'FAIL' if reason else 'PASS'}  {stage.name}  ({seconds}s)", flush=True)
        if reason:
            failed.append(stage.name)
            print("\n".join(f"      {line}" for line in reason.splitlines()), flush=True)
    return failed


def validate(stages: list[Stage], teardown: Stage) -> int:
    """Run the stages, then always the tear-down. 0: all passed. 130: Ctrl+C. 1: a stage failed."""
    failed: list[str] = []
    interrupted = False
    try:
        failed = run_stages(stages)
    except KeyboardInterrupt:
        interrupted = True
        print("Interrupted: removing what was started.", flush=True)
    failed += run_stages([teardown])
    if interrupted:
        return 130
    print(f"{len(stages) + 1 - len(failed)} of {len(stages) + 1} stages passed", flush=True)
    return 1 if failed else 0


def stop_like_ctrl_c(*_: object) -> None:
    raise KeyboardInterrupt  # `docker stop` or a CI cancel sends SIGTERM: treat it as Ctrl+C


def main() -> int:
    signal.signal(signal.SIGTERM, stop_like_ctrl_c)
    stages = [
        Stage("stack up and healthy", stack_up),
        Stage("seed", seed),
        Stage("lab test suite", lab_tests),
        Stage("contract check", contract_check),
        Stage("e2e collection", e2e_collection),
        Stage("ruff", ruff),
    ]
    return validate(stages, Stage("tear down", tear_down))


if __name__ == "__main__":
    sys.exit(main())
