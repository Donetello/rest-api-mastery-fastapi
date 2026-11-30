"""One error format for the whole API: RFC 9457 problem documents (application/problem+json)."""

import json
import logging
import re
from http import HTTPStatus

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var
from app.schemas.common import Problem

logger = logging.getLogger("app.errors")

PROBLEM_TYPE_BASE = "https://taskapi.example/problems/"
UNIQUE_VIOLATION = "23505"  # the PostgreSQL error code for a broken unique constraint


# What each error status looks like in the OpenAPI document. The handlers below build the real
# answers; this table only describes them, so /docs and openapi.json tell the truth.
PROBLEM_RESPONSES: dict[int, dict] = {
    401: {
        "model": Problem,
        "description": "Missing, expired or invalid credentials.",
        "headers": {"WWW-Authenticate": {"schema": {"type": "string"}}},
    },
    403: {"model": Problem, "description": "Signed in, but not allowed to do this."},
    404: {
        "model": Problem,
        "description": "No such resource, or it belongs to someone else (we never say which).",
    },
    409: {
        "model": Problem,
        "description": "The request clashes with the current state (duplicate e-mail, export not "
        "ready).",
    },
    422: {
        "model": Problem,
        "description": "The request is well-formed but breaks a rule. The errors array names each "
        "field.",
    },
    429: {
        "model": Problem,
        "description": "Rate limit reached. Wait for Retry-After seconds.",
        "headers": {"Retry-After": {"schema": {"type": "integer"}}},
    },
    503: {
        "model": Problem,
        "description": "A dependency the API needs is not reachable (the problem names it).",
    },
}


def problem_responses(*statuses: int) -> dict[int, dict]:
    """The documentation of the error statuses one route can answer with."""
    return {status: PROBLEM_RESPONSES[status] for status in statuses}


class AppError(Exception):
    """A failure the client should hear about. Subclasses fix the status, title and type."""

    status = 500
    title = "Internal Server Error"
    type_slug = "internal-error"
    errors: list[dict[str, str]] | None = None

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(AppError):
    status = 404
    title = "Not Found"
    type_slug = "not-found"


class ConflictError(AppError):
    status = 409
    title = "Conflict"
    type_slug = "conflict"


class ValidationProblem(AppError):
    status = 422
    title = "Unprocessable Content"
    type_slug = "validation-error"

    def __init__(self, errors: list[dict[str, str]]) -> None:
        super().__init__("The request did not pass validation.")
        self.errors = errors  # one {"field": ..., "message": ...} per bad field


class UnauthorizedError(AppError):
    status = 401
    title = "Unauthorized"
    type_slug = "unauthorized"


class ForbiddenError(AppError):
    status = 403
    title = "Forbidden"
    type_slug = "forbidden"


class ServiceUnavailableError(AppError):
    status = 503
    title = "Service Unavailable"
    type_slug = "service-unavailable"


class RateLimitedError(AppError):
    status = 429
    title = "Too Many Requests"
    type_slug = "rate-limited"

    def __init__(
        self, detail: str, retry_after: int, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(detail)
        self.retry_after = retry_after  # seconds; sent to the client as Retry-After
        self.headers = headers or {}  # more headers for the 429 (the X-RateLimit-* ones)


def problem_response(
    request: Request,
    status: int,
    title: str,
    type_slug: str,
    detail: str,
    errors: list[dict[str, str]] | None = None,
    headers: dict[str, str] | None = None,
) -> Response:
    body: dict[str, object] = {
        "type": PROBLEM_TYPE_BASE + type_slug,
        "title": title,
        "status": status,
        "detail": detail,
        "instance": request.url.path,
    }
    if errors is not None:
        body["errors"] = errors
    # json.dumps escapes every character (lone surrogates included), so rendering cannot fail.
    return Response(
        json.dumps(body), status_code=status, media_type="application/problem+json", headers=headers
    )


async def handle_app_error(request: Request, exc: AppError) -> Response:
    headers = {}
    if isinstance(exc, RateLimitedError):
        headers = {**exc.headers, "Retry-After": str(exc.retry_after)}
    if isinstance(exc, UnauthorizedError):
        headers["WWW-Authenticate"] = "Bearer"  # RFC 6750: how to authenticate on this API
    return problem_response(
        request, exc.status, exc.title, exc.type_slug, exc.detail, exc.errors, headers
    )


async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> Response:
    # Errors raised by the framework itself: unknown route (404), wrong method (405), ...
    try:
        phrase = HTTPStatus(exc.status_code).phrase
    except ValueError:
        phrase = "Error"
    slug = re.sub(r"[^a-z0-9]+", "-", phrase.lower()).strip("-")
    detail = exc.detail if isinstance(exc.detail, str) else phrase
    return problem_response(
        request, exc.status_code, phrase, slug, detail, headers=dict(exc.headers or {})
    )


async def handle_validation_error(request: Request, exc: RequestValidationError) -> Response:
    # Only the place and the message go out: never the "input" field, which echoes the raw value.
    errors = []
    for item in exc.errors():
        place = item["loc"][1:] if item["loc"][0] == "body" else item["loc"]
        field = "body" if item["type"] == "json_invalid" else ".".join(str(part) for part in place)
        message = item["msg"].removeprefix("Value error, ")
        errors.append({"field": field or "body", "message": message})
    return await handle_app_error(request, ValidationProblem(errors))


async def handle_integrity_error(request: Request, exc: IntegrityError) -> Response:
    # A database rule broken on a path nobody handled by hand.
    if getattr(exc.orig, "sqlstate", None) == UNIQUE_VIOLATION:
        return await handle_app_error(request, ConflictError("That value is already in use."))
    return await handle_unexpected(request, exc)


async def handle_unexpected(request: Request, exc: Exception) -> Response:
    logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    response = await handle_app_error(request, AppError("Something went wrong on our side."))
    # This handler runs outside the request-id middleware (Starlette's outermost layer), so it
    # adds the header itself.
    if (request_id := request_id_var.get()) is not None:
        response.headers["X-Request-ID"] = request_id
    return response


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(IntegrityError, handle_integrity_error)
    app.add_exception_handler(Exception, handle_unexpected)
