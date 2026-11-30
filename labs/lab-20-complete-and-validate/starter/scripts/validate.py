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
