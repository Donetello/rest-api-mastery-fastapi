"""Lab 3: the OpenAPI contract that every later lab is built and checked against."""

from functools import cache

import pytest
import yaml
from openapi_spec_validator import validate

from harness import lab_dir

LAB = 3

HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}

EXPECTED_STATUSES = {
    ("GET", "/health"): {"200"},
    ("GET", "/health/ready"): {"200", "503"},
    ("POST", "/auth/register"): {"201", "409", "422"},
    ("POST", "/auth/login"): {"200", "401", "429"},
    ("POST", "/auth/refresh"): {"200", "401"},
    ("POST", "/auth/logout"): {"204", "401"},
    ("GET", "/users/me"): {"200", "401"},
    ("GET", "/tasks"): {"200", "401", "422", "429"},
    ("POST", "/tasks"): {"201", "401", "422"},
    ("GET", "/tasks/{task_id}"): {"200", "401", "404"},
    ("PUT", "/tasks/{task_id}"): {"200", "401", "404", "422"},
    ("PATCH", "/tasks/{task_id}"): {"200", "401", "404", "422"},
    ("DELETE", "/tasks/{task_id}"): {"204", "401", "404"},
    ("POST", "/tasks/exports"): {"202", "401"},
    ("GET", "/tasks/exports/{export_id}"): {"200", "401", "404"},
    ("GET", "/tasks/exports/{export_id}/download"): {"200", "401", "404", "409"},
    ("GET", "/admin/users"): {"200", "401", "403"},
}


@cache
def contract() -> dict:
    text = (lab_dir(LAB) / "openapi.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def operations() -> list[tuple[str, str, dict]]:
    return [
        (method.upper(), path, operation)
        for path, item in contract()["paths"].items()
        for method, operation in item.items()
        if method in HTTP_METHODS
    ]


def operation_of(method: str, path: str) -> dict:
    return next(op for m, p, op in operations() if (m, p) == (method, path))


def resolve(node):
    """Follow a local `$ref` such as `#/components/responses/NotFound`."""
    while isinstance(node, dict) and "$ref" in node:
        target = contract()
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        node = target
    return node


def test_contract_is_valid_openapi_3_1():
    assert contract()["openapi"].startswith("3.1")
    assert contract()["servers"][0]["url"] == "/api/v1"
    validate(contract())


def test_contract_declares_exactly_the_agreed_operations():
    declared = {(method, path) for method, path, _ in operations()}
    assert declared == set(EXPECTED_STATUSES)


def test_every_error_response_uses_problem_json():
    checked = 0
    for method, path, operation in operations():
        for status, response in operation["responses"].items():
            if status.startswith(("4", "5")):
                content = resolve(response)["content"]
                assert list(content) == ["application/problem+json"], (method, path, status)
                schema = content["application/problem+json"]["schema"]
                assert schema == {"$ref": "#/components/schemas/Problem"}, (method, path, status)
                checked += 1
    assert checked > 20


def test_task_schema_enums_match():
    schemas = contract()["components"]["schemas"]
    for name in ("TaskRead", "TaskCreate", "TaskUpdate", "TaskReplace"):
        properties = schemas[name]["properties"]
        assert properties["status"]["enum"] == ["todo", "in_progress", "done"], name
        assert properties["priority"]["enum"] == ["low", "medium", "high"], name
    assert schemas["TaskRead"]["properties"]["status"]["default"] == "todo"
    assert schemas["TaskRead"]["properties"]["priority"]["default"] == "medium"


@pytest.mark.parametrize("key", sorted(EXPECTED_STATUSES))
def test_each_operation_declares_exactly_the_agreed_statuses(key):
    assert set(operation_of(*key)["responses"]) == EXPECTED_STATUSES[key]


def test_list_tasks_query_parameters_and_limits():
    params = {resolve(p)["name"]: resolve(p) for p in operation_of("GET", "/tasks")["parameters"]}
    assert set(params) == {"limit", "offset", "status", "priority", "due_before", "due_after", "sort"}
    limit, offset, sort = (params[name]["schema"] for name in ("limit", "offset", "sort"))
    assert (limit["minimum"], limit["maximum"], limit["default"]) == (1, 100, 20)
    assert (offset["minimum"], offset["default"]) == (0, 0)
    assert sort["default"] == "-created_at"
    assert params["due_before"]["schema"]["format"] == "date"


def test_schema_limits_and_fields_match_the_brief():
    schemas = contract()["components"]["schemas"]
    task = schemas["TaskRead"]["properties"]
    assert (task["title"]["minLength"], task["title"]["maxLength"]) == (1, 200)
    assert task["description"]["maxLength"] == 2000
    assert set(task) == {"id", "title", "description", "status", "priority", "due_date",
                         "completed_at", "owner_id", "created_at", "updated_at"}
    assert schemas["TaskCreate"]["required"] == ["title"]
    assert "required" not in schemas["TaskUpdate"]
    assert set(schemas["TaskPage"]["properties"]) == {"items", "total", "limit", "offset"}
    assert set(schemas["UserRead"]["properties"]) == {"id", "email", "full_name", "role", "created_at"}
    assert schemas["UserRead"]["properties"]["role"]["enum"] == ["user", "admin"]
    user = schemas["UserCreate"]["properties"]
    assert (user["full_name"]["minLength"], user["full_name"]["maxLength"]) == (1, 100)
    assert (user["password"]["minLength"], user["password"]["maxLength"]) == (8, 128)
    assert set(schemas["TokenPair"]["properties"]) == {"access_token", "refresh_token", "token_type", "expires_in"}
    assert schemas["ExportRead"]["properties"]["status"]["enum"] == ["pending", "running", "done", "failed"]
    assert set(schemas["Problem"]["properties"]) == {"type", "title", "status", "detail", "instance", "errors"}
    assert "errors" not in schemas["Problem"]["required"]


def test_patch_body_has_no_defaults():
    """A default means "used when left out", which contradicts "only the fields you send change"."""
    properties = contract()["components"]["schemas"]["TaskUpdate"]["properties"]
    assert [name for name, schema in properties.items() if "default" in schema] == []


def test_security_scheme_is_oauth2_password_flow():
    scheme = contract()["components"]["securitySchemes"]["OAuth2PasswordBearer"]
    assert scheme["type"] == "oauth2"
    assert scheme["flows"]["password"]["tokenUrl"] == "/api/v1/auth/login"


def test_creating_resources_returns_a_location_header():
    for key in (("POST", "/tasks"), ("POST", "/tasks/exports")):
        responses = operation_of(*key)["responses"]
        success = resolve(responses["201"] if "201" in responses else responses["202"])
        assert "Location" in success["headers"], key


def test_lab_serves_the_contract_over_http(api):
    resp = api.get("/openapi.yaml")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "text/plain; charset=utf-8"
    assert yaml.safe_load(resp.text)["info"]["title"]
