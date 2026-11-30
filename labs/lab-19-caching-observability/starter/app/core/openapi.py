"""What the OpenAPI document says beyond what FastAPI works out by itself."""

from fastapi import FastAPI
from fastapi.routing import APIRoute


def operation_id(route: APIRoute) -> str:
    """The function's name in camelCase (list_tasks -> listTasks): a good name in a client."""
    first, *rest = route.name.split("_")
    return first + "".join(word.capitalize() for word in rest)


def location_header(description: str) -> dict:
    """The documentation of a Location header, for a 201 or 202 answer."""
    return {"headers": {"Location": {"description": description, "schema": {"type": "string"}}}}


def cache_header() -> dict:
    """The documentation of the X-Cache header on the two cached reads."""
    description = "hit: served from the cache. miss: read from the database."
    schema = {"type": "string", "enum": ["hit", "miss"]}
    return {"headers": {"X-Cache": {"description": description, "schema": schema}}}


def document_problem_media_type(app: FastAPI) -> None:
    """Make every error answer in the document application/problem+json, as it is on the wire."""
    build_document = app.openapi

    def openapi() -> dict:
        document = build_document()  # FastAPI builds it once and keeps it
        for path in document["paths"].values():
            for operation in path.values():
                for status, response in operation["responses"].items():
                    content = response.get("content", {})
                    if int(status) >= 400 and "application/json" in content:
                        content["application/problem+json"] = content.pop("application/json")
        return document

    app.openapi = openapi
