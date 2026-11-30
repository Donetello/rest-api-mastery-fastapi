"""The OpenAPI document is part of the API: these tests keep it complete and honest."""

import json
from pathlib import Path

import httpx
import pytest

from scripts.export_openapi import render_document

ROOT = Path(__file__).resolve().parent.parent
METHODS = {"get", "put", "post", "delete", "patch"}


@pytest.fixture(scope="module")
def document() -> dict:
    return json.loads(render_document())


def operations(document: dict) -> list[tuple[str, str, dict]]:
    return [
        (method.upper(), path, operation)
        for path, item in document["paths"].items()
        for method, operation in item.items()
        if method in METHODS
    ]


def test_every_operation_has_a_summary_and_a_tag(document: dict):
    undocumented = [
        f"{method} {path}"
        for method, path, operation in operations(document)
        if not operation.get("tags")
        or operation["summary"].replace(" ", "").lower() == operation["operationId"].lower()
    ]  # FastAPI's own summary ("List Tasks", from the function name) does not count

    assert undocumented == []


def test_operation_ids_are_unique_and_read_like_method_names(document: dict):
    ids = [operation["operationId"] for _, _, operation in operations(document)]

    assert len(ids) == len(set(ids))
    assert all(name.isidentifier() and name[0].islower() and "_" not in name for name in ids)


def test_every_error_answer_is_a_problem_document(document: dict):
    for method, path, operation in operations(document):
        for status, response in operation["responses"].items():
            if int(status) >= 400:
                content = response["content"]
                where = f"{method} {path} {status}"
                assert list(content) == ["application/problem+json"], where
                schema = content["application/problem+json"]["schema"]
                assert schema == {"$ref": "#/components/schemas/Problem"}, where
    assert "HTTPValidationError" not in json.dumps(document)  # FastAPI's own 422 is replaced


def test_the_security_scheme_is_oauth2_password(document: dict):
    scheme = document["components"]["securitySchemes"]["OAuth2PasswordBearer"]

    assert scheme["type"] == "oauth2"
    assert scheme["flows"]["password"]["tokenUrl"] == "/api/v1/auth/login"


def test_every_object_schema_has_an_example(document: dict):
    without = [
        name
        for name, schema in document["components"]["schemas"].items()
        if "properties" in schema and not schema.get("examples")
        if not name.startswith("Body_")  # made by FastAPI from the login form
    ]

    assert without == []


def test_local_only_routes_are_not_documented(document: dict):
    assert [path for path in document["paths"] if "/demo" in path] == []


def test_the_committed_openapi_json_is_what_the_app_generates():
    committed = (ROOT / "openapi.json").read_text(encoding="utf-8")

    assert committed == render_document(), "run: python -m scripts.export_openapi"


async def test_the_document_and_the_docs_pages_are_served(client: httpx.AsyncClient):
    assert (await client.get("/openapi.json")).json()["info"]["version"] == "1.0.0"
    assert (await client.get("/docs")).status_code == 200
