"""validate.py only ever works in its own Compose project, whatever your shell says."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

import scripts.validate as validate_script

LAB = Path(__file__).resolve().parents[2]


@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> list[tuple[list[str], dict[str, str]]]:
    """Every command validate would run, with the environment it would run it in; nothing runs."""
    seen: list[tuple[list[str], dict[str, str]]] = []
    monkeypatch.setattr(
        validate_script, "run", lambda command, env=None: seen.append((command, env)) or ""
    )
    return seen


def project_in(environment: dict[str, str]) -> str:
    """The project name a fresh `import scripts.validate` settles on, with this environment."""
    code = "import scripts.validate as v; print(v.PROJECT)"
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("COMPOSE_PROJECT_NAME", "VALIDATE_PROJECT_NAME")
    }
    done = subprocess.run(
        [sys.executable, "-c", code],
        cwd=LAB,
        env={**env, **environment},
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def test_the_project_name_ignores_the_one_in_your_shell():
    assert project_in({"COMPOSE_PROJECT_NAME": "mine"}) == "task-api-validate"


def test_validate_project_name_is_the_one_variable_that_renames_it():
    assert (
        project_in({"VALIDATE_PROJECT_NAME": "throwaway", "COMPOSE_PROJECT_NAME": "mine"})
        == "throwaway"
    )


def test_every_docker_command_names_the_validate_project_and_hides_yours(
    monkeypatch: pytest.MonkeyPatch, commands: list[tuple[list[str], dict[str, str]]]
):
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "mine")
    validate_script.compose("up", "-d")
    validate_script.compose("--profile", "e2e", "run", "--rm", "e2e")
    validate_script.tear_down()
    assert len(commands) == 3
    for command, env in commands:
        assert command[:4] == ["docker", "compose", "-p", validate_script.PROJECT]
        assert "mine" not in command
        assert "COMPOSE_PROJECT_NAME" not in env  # a COMPOSE_PROJECT_NAME line in .env loses to -p
    assert "mine" != validate_script.PROJECT


@pytest.mark.parametrize("blank", ["", " ", "  \t "])
def test_an_empty_or_blank_project_name_is_never_passed_to_docker(blank: str):
    assert (
        project_in({"VALIDATE_PROJECT_NAME": blank, "COMPOSE_PROJECT_NAME": "mine"})
        == "task-api-validate"
    )


def test_a_padded_project_name_is_trimmed():
    assert project_in({"VALIDATE_PROJECT_NAME": "  throwaway "}) == "throwaway"
