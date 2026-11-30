"""The claims of SECURITY-CHECKLIST.md that no other test makes: what the API cannot be asked."""

import json
import re
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.config import Settings
from scripts.export_openapi import render_document

LAB = Path(__file__).resolve().parent.parent
URL_WORDS = re.compile(r"url|uri|callback|webhook|redirect|endpoint", re.IGNORECASE)
SECRET_WORDS = re.compile(r"password|hash|secret", re.IGNORECASE)


@pytest.fixture(scope="module")
def document() -> dict:
    return json.loads(render_document())


def test_no_request_can_hand_the_server_an_address_to_call(document: dict):
    names = []
    for path, item in document["paths"].items():
        for operation in item.values():
            names += [f"{path}: {p['name']}" for p in operation.get("parameters", [])]
    for name, schema in document["components"]["schemas"].items():
        if not name.endswith(("Create", "Replace", "Update", "Request")):  # the inputs
            continue
        names += [f"{name}.{field}" for field in schema.get("properties", {})]
    assert len(names) > 10  # it looked at something
    assert [name for name in names if URL_WORDS.search(name.split(": ")[-1])] == []


def test_no_response_schema_has_a_password_or_a_hash_in_it(document: dict):
    responses = {"UserRead", "TaskRead", "TaskPage", "TokenPair", "ExportRead"}
    fields = [
        f"{name}.{field}"
        for name, schema in document["components"]["schemas"].items()
        if name in responses
        for field in schema.get("properties", {})
    ]
    assert fields != []
    assert [field for field in fields if SECRET_WORDS.search(field)] == []


@pytest.mark.parametrize("key", ["", "too-short", "x" * 31])
def test_the_app_refuses_to_start_with_a_missing_or_short_signing_key(
    monkeypatch: pytest.MonkeyPatch, key: str
):
    monkeypatch.setenv("SECRET_KEY", key)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)  # type: ignore[call-arg]
    assert "too-short" not in str(error.value)  # the rejected value is never echoed


def test_every_port_compose_publishes_is_on_loopback_only():
    services = yaml.safe_load((LAB / "compose.yaml").read_text(encoding="utf-8"))["services"]
    published = [port for service in services.values() for port in service.get("ports", [])]
    assert published != []
    assert [port for port in published if not port.startswith("127.0.0.1:")] == []


def test_the_image_runs_as_an_unprivileged_user_and_carries_no_secret():
    dockerfile = (LAB / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"^USER 10001$", dockerfile, re.MULTILINE)  # not root
    assert not re.search(r"^(ENV|ARG)\s+\S*(SECRET|PASSWORD|KEY)", dockerfile, re.MULTILINE)
    assert (
        "SEED_DEMO_DATA" not in dockerfile
    )  # the demo accounts are off unless Compose turns them on
