"""Prometheus metrics: requests counted and timed by method, route template and status.

The label is the route's template (/api/v1/tasks/{task_id}), never the path that was asked for
(/api/v1/tasks/7): one series per route, not one per task id. A path that matches no route gets
the fixed label "unmatched", so a scanner cannot make the number of series grow.
"""

import time

from fastapi import FastAPI, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from starlette.types import ASGIApp, Message, Receive, Scope, Send

METRICS_PATH = "/metrics"
UNMATCHED = "unmatched"
LABELS = ["method", "route", "status"]


def route_template(scope: Scope) -> str:
    """The matched route as written (/api/v1/tasks/{task_id}), or "unmatched" if none matched.

    The route object only knows its own part of the path (/tasks/{task_id}): the prefix it was
    included under (/api/v1) is whatever the real path has in front of that part.
    """
    route = scope.get("route")
    if route is None:
        return UNMATCHED
    try:
        matched = route.path.format(**scope.get("path_params", {}))  # /tasks/7
    except (KeyError, IndexError, ValueError):  # a path converter such as {name:path}
        return route.path
    return scope["path"].removesuffix(matched) + route.path


class MetricsMiddleware:
    def __init__(self, app: ASGIApp, registry: CollectorRegistry) -> None:
        self.app = app
        self.requests = Counter(
            "http_requests_total", "Requests answered.", LABELS, registry=registry
        )
        self.latency = Histogram(
            "http_request_duration_seconds",
            "Seconds to answer a request.",
            LABELS,
            registry=registry,
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == METRICS_PATH:  # scraping is not traffic
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        status = 500  # the app raised before it answered

        async def send_and_note(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_note)
        finally:
            labels = (scope["method"], route_template(scope), str(status))
            self.requests.labels(*labels).inc()
            self.latency.labels(*labels).observe(time.perf_counter() - started)


def add_metrics(app: FastAPI) -> None:
    """Count every request, and publish the numbers at GET /metrics (not part of the API)."""
    registry = CollectorRegistry()  # this app's own: a second app in a test has its own numbers
    app.add_middleware(MetricsMiddleware, registry=registry)

    @app.get(METRICS_PATH, include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
