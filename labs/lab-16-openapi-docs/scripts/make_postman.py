"""Write the Postman collection and environment from openapi.json (standard library only).

Usage: python -m scripts.make_postman [openapi.json] [output folder]

Defaults: openapi.json, and the postman/ folder. Run it again after every change to the API:
one request per operation, grouped in a folder per tag, nothing written by hand. Import the
collection and the environment in Postman, pick the environment, run "Login": it stores the
tokens in the collection variables access_token and refresh_token, and every protected request
sends the access token as a bearer token.
"""

import json
import sys
from pathlib import Path

API_PREFIX = "/api/v1"
METHOD_ORDER = ["get", "post", "put", "patch", "delete"]
BASE_URL = "http://localhost:8000" + API_PREFIX
SCHEMA = "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
# Sample form values for the login request (made-up, like the examples in the schemas).
FORM_SAMPLES = {"username": "ada@example.com", "password": "sample-password-not-real"}
STORE_TOKENS = [  # the test script of every request that answers with a token pair
    "if (pm.response.code === 200) {",
    "    const tokens = pm.response.json();",
    '    pm.collectionVariables.set("access_token", tokens.access_token);',
    '    pm.collectionVariables.set("refresh_token", tokens.refresh_token);',
    "}",
]


def resolve(document: dict, schema: dict) -> dict:
    """Follow a $ref like #/components/schemas/TaskCreate to the schema itself."""
    if "$ref" in schema:
        return document["components"]["schemas"][schema["$ref"].split("/")[-1]]
    return schema


def example_body(document: dict, schema: dict) -> dict:
    example = dict(resolve(document, schema).get("examples", [{}])[0])
    if "refresh_token" in example:
        example["refresh_token"] = "{{refresh_token}}"  # the one the last login stored
    return example


def build_body(document: dict, operation: dict) -> dict | None:
    content = operation.get("requestBody", {}).get("content", {})
    if "application/json" in content:
        example = example_body(document, content["application/json"]["schema"])
        return {
            "mode": "raw",
            "raw": json.dumps(example, indent=2),
            "options": {"raw": {"language": "json"}},
        }
    if "application/x-www-form-urlencoded" in content:
        schema = resolve(document, content["application/x-www-form-urlencoded"]["schema"])
        fields = [{"key": name, "value": FORM_SAMPLES.get(name, "")} for name in schema["required"]]
        return {"mode": "urlencoded", "urlencoded": fields}
    return None


def build_url(path: str, operation: dict) -> dict:
    route = path.removeprefix(API_PREFIX)
    parts = route.strip("/").split("/")
    parameters = operation.get("parameters", [])
    return {
        "raw": "{{baseUrl}}" + route.replace("{", ":").replace("}", ""),
        "host": ["{{baseUrl}}"],
        "path": [part.replace("{", ":").replace("}", "") for part in parts],
        "query": [
            {
                "key": p["name"],
                "value": str(p["schema"].get("default", "")),
                "disabled": not p.get("required", False),  # off until you tick it in Postman
            }
            for p in parameters
            if p["in"] == "query"
        ],
        "variable": [{"key": p["name"], "value": "1"} for p in parameters if p["in"] == "path"],
    }


def build_request(document: dict, path: str, method: str, operation: dict) -> dict:
    protected = bool(operation.get("security"))
    bearer = [{"key": "token", "value": "{{access_token}}", "type": "string"}]
    request = {
        "method": method.upper(),
        "header": [],
        "url": build_url(path, operation),
        "auth": {"type": "bearer", "bearer": bearer} if protected else {"type": "noauth"},
        "description": operation.get("description", operation["summary"]),
    }
    body = build_body(document, operation)
    if body:
        request["body"] = body
    item = {"name": operation["summary"], "request": request, "response": []}
    if "TokenPair" in json.dumps(operation["responses"]):
        item["event"] = [
            {"listen": "test", "script": {"type": "text/javascript", "exec": STORE_TOKENS}}
        ]
    return item


def build_collection(document: dict) -> dict:
    folders = {tag["name"]: [] for tag in document["tags"]}  # the order the API declares
    for path, item in document["paths"].items():
        for method in sorted(item, key=METHOD_ORDER.index):
            operation = item[method]
            folders[operation["tags"][0]].append(build_request(document, path, method, operation))
    descriptions = {tag["name"]: tag["description"] for tag in document["tags"]}
    return {
        "info": {
            "name": document["info"]["title"],
            "description": document["info"]["description"].strip(),
            "schema": SCHEMA,
        },
        "variable": [
            {"key": "baseUrl", "value": BASE_URL},
            {"key": "access_token", "value": ""},
            {"key": "refresh_token", "value": ""},
        ],
        "item": [
            {"name": name, "description": descriptions[name], "item": requests}
            for name, requests in folders.items()
        ],
    }


def build_environment() -> dict:
    return {
        "name": "Task API (local)",
        "values": [{"key": "baseUrl", "value": BASE_URL, "type": "default", "enabled": True}],
        "_postman_variable_scope": "environment",
    }


def write_json(path: Path, content: dict) -> None:
    path.write_bytes((json.dumps(content, indent=2) + "\n").encode("utf-8"))
    print(f"wrote {path}")


def main(argv: list[str]) -> int:
    source = Path(argv[0]) if argv else Path("openapi.json")
    folder = Path(argv[1]) if len(argv) > 1 else Path("postman")
    document = json.loads(source.read_text(encoding="utf-8"))
    folder.mkdir(exist_ok=True)
    write_json(folder / "task-api.postman_collection.json", build_collection(document))
    write_json(folder / "local.postman_environment.json", build_environment())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
