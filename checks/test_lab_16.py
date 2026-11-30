"""Lab 16: the API documents itself (summaries, tags, operation ids, problem+json errors, examples),
openapi.json is generated deterministically, it keeps the promises of the lab 3 contract (checked by
scripts/contract_check.py, with the unbuilt readiness probe listed as pending), and a Postman collection
is generated from it. The lab's own suite still passes."""

import json
import re
import uuid

import httpx
import pytest
import yaml

from harness import lab_dir, run_in_lab
from helpers import auth_headers, problem, register

LAB = 16
PREFIX = "/api/v1"
METHODS = ("get", "put", "post", "delete", "patch")
PUBLIC = {
    "/api/v1/auth/register",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
    "/api/v1/health",
}

# Runs inside a temporary copy of the lab with no database running: the real command-line tools, on the
# committed document and on mutated copies of it.
TOOLS_SCRIPT = """
import json, pathlib, shutil, subprocess, sys, tempfile

def run(*args):
    result = subprocess.run([sys.executable, "-m", *args], capture_output=True, text=True)
    return {"code": result.returncode, "out": result.stdout, "err": result.stderr[-1500:]}

work = pathlib.Path(tempfile.mkdtemp())
committed = pathlib.Path("openapi.json").read_text(encoding="utf-8")
results = {"committed": committed}

results["export"] = run("scripts.export_openapi", str(work / "fresh.json"))
results["fresh"] = (work / "fresh.json").read_text(encoding="utf-8")
results["check"] = run("scripts.contract_check", "contract/openapi.yaml", "openapi.json")

def check_mutated(name, mutate):
    mutated = json.loads(committed)
    mutate(mutated)
    path = work / (name + ".json")
    path.write_text(json.dumps(mutated), encoding="utf-8")
    results[name] = run("scripts.contract_check", "contract/openapi.yaml", str(path))

def change_success(document):
    responses = document["paths"]["/api/v1/tasks"]["post"]["responses"]
    responses["200"] = responses.pop("201")

def rename_property(document):
    properties = document["components"]["schemas"]["TaskRead"]["properties"]
    properties["deadline"] = properties.pop("due_date")

check_mutated("path_removed", lambda d: d["paths"].pop("/api/v1/tasks/{task_id}"))
check_mutated("path_added", lambda d: d["paths"].update({"/api/v1/extra": {"get": {"responses": {"200": {}}}}}))
check_mutated("error_removed", lambda d: d["paths"]["/api/v1/tasks"]["get"]["responses"].pop("401"))
check_mutated("success_changed", change_success)
check_mutated("property_renamed", rename_property)
check_mutated("status_undeclared", lambda d: d["paths"]["/api/v1/health"]["get"]["responses"].update({"409": {}}))
check_mutated("default_key", lambda d: d["paths"]["/api/v1/health"]["get"]["responses"].update({"default": {}}))
check_mutated("no_operations", lambda d: d["paths"].clear())
check_mutated("schema_removed", lambda d: d["components"]["schemas"].pop("Problem"))

# Listing a built operation as pending is an error, and so is a typo; an empty list reports the probe missing.
lists = {"pending_built": "GET /health\\n", "pending_unknown": "GET /nothing\\n", "pending_empty": "# nothing\\n"}
for name, lines in lists.items():
    folder = work / name
    shutil.copytree("contract", folder)
    (folder / "pending.txt").write_text(lines, encoding="utf-8")
    results[name] = run("scripts.contract_check", str(folder / "openapi.yaml"), "openapi.json")

results["no_such_file"] = run("scripts.contract_check", "contract/openapi.yaml", str(work / "missing.json"))
results["postman"] = run("scripts.make_postman", "openapi.json", str(work / "postman"))
postman = work / "postman"
results["postman_collection"] = (postman / "task-api.postman_collection.json").read_text(encoding="utf-8")
results["postman_environment"] = (postman / "local.postman_environment.json").read_text(encoding="utf-8")
print(json.dumps(results))
"""


@pytest.fixture(scope="module")
def tools() -> dict:
    result = run_in_lab(LAB, ["uv", "run", "python", "-c", TOOLS_SCRIPT], with_services=False)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-3000:]
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.fixture(scope="module")
def document(tools) -> dict:
    return json.loads(tools["committed"])


def operations(document: dict) -> list[tuple[str, str, dict]]:
    return [
        (method.upper(), path, operation)
        for path, item in document["paths"].items()
        for method, operation in item.items()
        if method in METHODS
    ]


def test_lab_suite_passes():
    result = run_in_lab(LAB, ["uv", "run", "pytest", "-q"])
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-2000:]
    assert re.search(r"\d+ passed", result.stdout), result.stdout[-1000:]
    assert "Required test coverage of 85% reached" in result.stdout


def test_every_operation_has_summary_and_tag(document):
    assert len(operations(document)) == 16  # the contract's 17, less the readiness probe that lab 19 builds
    for method, path, operation in operations(document):
        summary = operation.get("summary", "").strip()
        # FastAPI makes "List Tasks" from the function name when nobody wrote a summary.
        assert summary, f"{method} {path}: no summary"
        assert summary.replace(" ", "").lower() != operation["operationId"].lower(), f"{method} {path}"
        assert operation.get("tags"), f"{method} {path}: no tag"
        assert re.fullmatch(r"[a-z][A-Za-z0-9]*", operation["operationId"]), operation["operationId"]
    tags = {tag["name"]: tag.get("description") for tag in document["tags"]}
    assert list(tags) == ["Health", "Auth", "Users", "Tasks", "Exports", "Admin"]
    assert all(tags.values()), tags
    assert document["info"]["title"] == "Task Management API"
    assert document["info"]["version"] == "1.1.0"
    assert document["info"]["description"].strip() and document["info"]["contact"]


def test_every_error_status_documents_problem_json(document):
    for method, path, operation in operations(document):
        for status, response in operation["responses"].items():
            if int(status) >= 400:
                content = response["content"]
                assert list(content) == ["application/problem+json"], f"{method} {path} {status}"
                schema = content["application/problem+json"]["schema"]
                assert schema == {"$ref": "#/components/schemas/Problem"}
    assert "HTTPValidationError" not in json.dumps(document)
    assert "ValidationError" not in document["components"]["schemas"]
    problem_properties = document["components"]["schemas"]["Problem"]["properties"]
    assert set(problem_properties) == {"type", "title", "status", "detail", "instance", "errors"}


def test_security_scheme_is_oauth2_password(document):
    scheme = document["components"]["securitySchemes"]["OAuth2PasswordBearer"]
    assert scheme["type"] == "oauth2"
    assert scheme["flows"]["password"]["tokenUrl"] == "/api/v1/auth/login"
    for _, path, operation in operations(document):
        assert bool(operation.get("security")) == (path not in PUBLIC), path


def test_demo_routes_are_not_in_the_document(document):
    # The check runs the lab with ENVIRONMENT=local, where the demo routes are mounted.
    assert [path for path in document["paths"] if "demo" in path] == []


def test_committed_openapi_json_is_up_to_date(tools):
    assert tools["export"]["code"] == 0, tools["export"]["err"]
    assert tools["committed"] == tools["fresh"], "run: python -m scripts.export_openapi"
    assert tools["fresh"].endswith("}\n") and not tools["fresh"].endswith("\n\n")
    fresh = json.loads(tools["fresh"])
    assert list(fresh) == sorted(fresh)  # keys sorted, and nothing with a date in it


def test_schemas_have_examples(document):
    for name, schema in document["components"]["schemas"].items():
        if "properties" in schema and not name.startswith("Body_"):
            assert schema.get("examples"), f"schema {name} has no example"


def test_contract_is_the_lab_3_contract_plus_added_responses():
    original = yaml.safe_load((lab_dir(3) / "openapi.yaml").read_text(encoding="utf-8"))
    amended = yaml.safe_load((lab_dir(LAB) / "contract" / "openapi.yaml").read_text(encoding="utf-8"))
    assert (original["info"]["version"], amended["info"]["version"]) == ("1.0.0", "1.1.0")
    original["info"]["version"] = amended["info"]["version"]
    added = 0
    for path, item in amended["paths"].items():
        for method, operation in item.items():
            if method not in METHODS:
                continue
            before = original["paths"][path][method]["responses"]  # KeyError: an operation was removed
            for status in [status for status in operation["responses"] if status not in before]:
                entry = operation["responses"].pop(status)
                assert entry in ({"$ref": "#/components/responses/TooManyRequests"},
                                 {"$ref": "#/components/responses/ValidationFailed"}), (path, method, status)
                assert status in ("422", "429")
                added += 1
    assert amended == original  # nothing else changed: operations, parameters, schemas, properties
    assert added == 15


def test_changelog_lists_the_added_statuses_and_the_api_version_matches(document):
    changelog = (lab_dir(LAB) / "contract" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## 1.1.0" in changelog and "## 1.0.0" in changelog
    for operation in ("PUT /tasks/{task_id}", "POST /auth/login", "GET /tasks/exports/{export_id}/download"):
        assert f"`{operation}`" in changelog, operation
    contract = yaml.safe_load((lab_dir(LAB) / "contract" / "openapi.yaml").read_text(encoding="utf-8"))
    assert document["info"]["version"] == contract["info"]["version"]  # the API implements this contract


def test_pending_lists_only_the_readiness_probe():
    lines = (lab_dir(LAB) / "contract" / "pending.txt").read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if line.strip() and not line.startswith("#")] == ["GET /health/ready"]


def test_contract_check_passes(tools):
    check = tools["check"]
    assert check["code"] == 0, check["out"]
    assert "pending  GET /health/ready" in check["out"]
    assert "OK" in check["out"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("path_removed", "MISSING  GET /tasks/{task_id}"),
        ("default_key", "RESPONSE GET /health: the API uses 'default', which is not a status code"),
        ("status_undeclared", "ERRORS   GET /health: not in the contract: [409]"),
        ("path_added", "EXTRA    GET /extra"),
        ("error_removed", "ERRORS   GET /tasks: not documented: [401]"),
        ("success_changed", "SUCCESS  POST /tasks: contract [201], API [200]"),
        ("property_renamed", "SCHEMA   TaskRead: properties missing ['due_date'], unexpected ['deadline']"),
        ("schema_removed", "SCHEMA   Problem: in the contract, not in the API"),
        ("pending_built", "PENDING  GET /health: the API builds it"),
        ("pending_unknown", "PENDING  GET /nothing: not in the contract"),
        ("pending_empty", "MISSING  GET /health/ready"),
    ],
)
def test_contract_check_fails_when_the_api_drifts(tools, name, expected):
    run = tools[name]
    assert run["code"] == 1, run["out"]
    assert expected in run["out"], run["out"]
    assert "FAILED" in run["out"]


def test_contract_check_reports_unreadable_input(tools):
    assert tools["no_such_file"]["code"] == 2


def test_contract_check_refuses_a_document_with_no_operations(tools):
    assert tools["no_operations"]["code"] == 2
    assert "no operations" in tools["no_operations"]["out"]


def test_postman_collection_covers_every_operation(tools, document):
    assert tools["postman"]["code"] == 0, tools["postman"]["err"]
    collection = json.loads(tools["postman_collection"])
    assert collection["info"]["schema"].endswith("/v2.1.0/collection.json")
    assert {"baseUrl", "access_token", "refresh_token"} <= {v["key"] for v in collection["variable"]}
    assert [folder["name"] for folder in collection["item"]] == [tag["name"] for tag in document["tags"]]

    requests = {}
    for folder in collection["item"]:
        for item in folder["item"]:
            raw = item["request"]["url"]["raw"].removeprefix("{{baseUrl}}")
            path = PREFIX + re.sub(r":(\w+)", r"{\1}", raw)
            requests[(item["request"]["method"], path)] = item
    assert set(requests) == {(method, path) for method, path, _ in operations(document)}

    for method, path, operation in operations(document):
        item = requests[(method, path)]
        wanted = "bearer" if operation.get("security") else "noauth"
        assert item["request"]["auth"]["type"] == wanted, (method, path)
        assert item["name"] == operation["summary"]

    login = requests[("POST", "/api/v1/auth/login")]
    script = "\n".join(login["event"][0]["script"]["exec"])
    assert 'collectionVariables.set("access_token"' in script
    assert 'collectionVariables.set("refresh_token"' in script
    assert login["request"]["body"]["mode"] == "urlencoded"


def test_postman_files_are_committed_and_current(tools):
    folder = lab_dir(LAB) / "postman"
    collection = (folder / "task-api.postman_collection.json").read_text(encoding="utf-8")
    environment = (folder / "local.postman_environment.json").read_text(encoding="utf-8")
    assert collection == tools["postman_collection"], "run: python -m scripts.make_postman"
    assert environment == tools["postman_environment"], "run: python -m scripts.make_postman"
    value = json.loads(environment)["values"][0]
    assert (value["key"], value["value"]) == ("baseUrl", "http://localhost:8000/api/v1")


def test_postman_files_hold_no_real_secret():
    for path in (lab_dir(LAB) / "postman").iterdir():
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"eyJ[A-Za-z0-9_-]{10,}\.", text), path.name  # a JWT
        assert "SECRET_KEY" not in text, path.name


def test_the_running_server_serves_the_committed_document(api: httpx.Client, document):
    served = api.get("/openapi.json")
    assert served.status_code == 200
    assert served.json() == document
    assert api.get("/docs").status_code == 200


def test_documented_error_statuses_are_the_real_ones(api: httpx.Client, document):
    def documented(method: str, path: str) -> set[str]:
        return set(document["paths"][path][method.lower()]["responses"])

    unauthenticated = api.get(f"{PREFIX}/tasks")
    assert unauthenticated.status_code == 401 and "401" in documented("GET", "/api/v1/tasks")
    assert problem(unauthenticated)["status"] == 401
    assert unauthenticated.headers["www-authenticate"] == "Bearer"  # the documented header

    bad_register = api.post(f"{PREFIX}/auth/register", json={"email": "not-an-email"})
    assert bad_register.status_code == 422 and "422" in documented("POST", "/api/v1/auth/register")
    assert {error["field"] for error in problem(bad_register)["errors"]} >= {"email", "password"}

    email = f"docs-{uuid.uuid4().hex[:10]}@example.com"
    register(api, email)
    again = {"email": email, "full_name": "Again", "password": "Password123!"}
    assert api.post(f"{PREFIX}/auth/register", json=again).status_code == 409
    assert "409" in documented("POST", "/api/v1/auth/register")

    headers = auth_headers(api, email)
    assert api.get(f"{PREFIX}/tasks/0", headers=headers).status_code == 422
    assert "422" in documented("GET", "/api/v1/tasks/{task_id}")
    missing = api.get(f"{PREFIX}/tasks/999999", headers=headers)
    assert missing.status_code == 404 and "404" in documented("GET", "/api/v1/tasks/{task_id}")
    assert api.get(f"{PREFIX}/admin/users", headers=headers).status_code == 403
    assert "403" in documented("GET", "/api/v1/admin/users")

    assert api.get(f"{PREFIX}/health").json() == {"status": "ok"}  # exactly the contract's HealthStatus
