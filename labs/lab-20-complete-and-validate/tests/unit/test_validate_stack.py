"""Stage 1 refuses ports somebody else holds, and no other stage then touches what answers there."""

import socket

import pytest

import scripts.validate as validate_script
from scripts.validate import StageFailed


@pytest.fixture
def no_docker(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    seen: list[list[str]] = []
    monkeypatch.setattr(
        validate_script, "run", lambda command, env=None: seen.append(command) or ""
    )
    monkeypatch.setitem(validate_script.STACK, "up", False)
    return seen


@pytest.fixture
def held_port(monkeypatch: pytest.MonkeyPatch):
    """A port somebody is listening on, offered to validate as the API's."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        monkeypatch.setenv("API_PORT", str(port))
        yield port


def test_a_port_that_is_taken_fails_stage_1_by_name_before_docker_is_called(
    no_docker, held_port: int
):
    with pytest.raises(StageFailed) as error:
        validate_script.stack_up()
    assert f"port {held_port} (API_PORT) is already in use" in str(error.value)
    assert no_docker == []
    assert validate_script.STACK["up"] is False


def test_free_ports_let_stage_1_start_the_stack(no_docker, monkeypatch: pytest.MonkeyPatch):
    for name in validate_script.PORTS:
        with socket.socket() as spare:
            spare.bind(("127.0.0.1", 0))
            monkeypatch.setenv(name, str(spare.getsockname()[1]))
    validate_script.stack_up()
    assert no_docker and validate_script.STACK["up"] is True


@pytest.mark.parametrize("stage", ["seed", "lab_tests", "contract_check", "e2e_collection"])
def test_the_stages_that_need_the_stack_fail_without_touching_anything(no_docker, stage: str):
    with pytest.raises(StageFailed, match="stack not up"):
        getattr(validate_script, stage)()
    assert no_docker == []
