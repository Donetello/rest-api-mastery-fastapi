"""Two pure ASGI middlewares: a request id on everything, and one access-log line per request.

Pure ASGI (a class with __call__) rather than BaseHTTPMiddleware: it runs in the request's own task,
so the ContextVars set here are visible to the route and to every log line it writes.
"""

import logging
import re
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import request_id_var, user_id_var

REQUEST_ID_HEADER = "X-Request-ID"
# A request id from outside goes into logs and a response header: only plain, short ones are kept.
SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
QUIET_PATHS = {"/api/v1/health", "/api/v1/health/ready", "/metrics"}  # probes: debug, not info

access_logger = logging.getLogger("app.access")


def incoming_request_id(scope: Scope) -> str | None:
    """The caller's X-Request-ID if it is a sane one; None otherwise (a new one is made)."""
    value = Headers(scope=scope).get(REQUEST_ID_HEADER)
    return value if value is not None and SAFE_REQUEST_ID.fullmatch(value) else None


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = incoming_request_id(scope) or uuid.uuid4().hex
        request_id_var.set(request_id)  # every log line from here on carries it

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        await self.app(scope, receive, send_with_id)


class AccessLogMiddleware:
    """One line per request: method, path, status, duration and, once known, the user.

    Never the query string, the headers or a body: they can hold passwords and tokens.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = 500  # stays 500 if the app raises before it answers: the server sends a 500
        user_id_var.set(None)  # set again by the route's sign-in, if there is one

        async def send_and_note(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_note)
        finally:
            path = scope["path"]
            access_logger.log(
                logging.DEBUG if path in QUIET_PATHS else logging.INFO,
                "%s %s %s",
                scope["method"],
                path,
                status,
                extra={
                    "method": scope["method"],
                    "path": path,
                    "status": status,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
