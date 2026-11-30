from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.config import get_settings
from app.core.cache import TaskCache
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.metrics import add_metrics
from app.core.middleware import AccessLogMiddleware, RequestIdMiddleware
from app.core.openapi import document_problem_media_type, operation_id
from app.core.rate_limit import InMemoryStore, choose_store
from app.core.redis_client import make_redis
from app.db.session import engine
from app.services.notifications import TIMEOUT, NotificationClient

DESCRIPTION = """
The API this course builds, documented by the application itself.

Create an account with `POST /auth/register`, sign in with `POST /auth/login`, and send the access
token as `Authorization: Bearer <token>`. Every error is an `application/problem+json` document.
"""

TAGS = [
    {"name": "Health", "description": "Is the process up?"},
    {"name": "Auth", "description": "Create an account, sign in, refresh a token, sign out."},
    {"name": "Users", "description": "The signed-in user."},
    {"name": "Tasks", "description": "Your tasks: create, list, read, change and delete."},
    {"name": "Exports", "description": "CSV exports of your tasks, built in the background."},
    {"name": "Admin", "description": "For administrators only."},
]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    async with httpx.AsyncClient(base_url=settings.notify_base_url, timeout=TIMEOUT) as http:
        app.state.notifier = NotificationClient(http)  # one client, closed when the app stops
        redis = make_redis(settings.redis_url)  # one client too
        app.state.redis = redis
        app.state.cache = TaskCache(redis, settings.cache_ttl_seconds, settings.cache_enabled)
        app.state.rate_limit_store = await choose_store(redis)  # Redis if it answers now
        yield
        await redis.aclose()
    await engine.dispose()


def create_app() -> FastAPI:
    configure_logging(get_settings().log_format)
    app = FastAPI(
        title="Task Management API",
        version="1.1.0",
        description=DESCRIPTION,
        contact={"name": "Task API course", "url": "https://taskapi.example/support"},
        openapi_tags=TAGS,
        generate_unique_id_function=operation_id,  # one rule for every operationId
        lifespan=lifespan,
    )
    document_problem_media_type(app)
    origins = get_settings().cors_origins
    if origins:  # no origins configured, no CORS headers at all
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,  # exact origins; credentials are not allowed, so no wildcard
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Location", "Retry-After"],
        )
    app.state.rate_limit_store = InMemoryStore()  # until the lifespan has chosen the real one
    register_error_handlers(app)
    app.include_router(api_router, prefix="/api/v1")
    add_metrics(app)  # GET /metrics, at the root and outside the OpenAPI document
    # The last one added is the outermost: the request id exists before anything else logs.
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(RequestIdMiddleware)
    return app


app = create_app()
