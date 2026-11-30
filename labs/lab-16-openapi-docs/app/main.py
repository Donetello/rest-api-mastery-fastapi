from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.errors import register_error_handlers
from app.core.openapi import document_problem_media_type, operation_id
from app.core.rate_limit import InMemoryStore
from app.db.session import engine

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
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Task Management API",
        version="1.0.0",
        description=DESCRIPTION,
        contact={"name": "Task API course", "url": "https://taskapi.example/support"},
        openapi_tags=TAGS,
        generate_unique_id_function=operation_id,  # one rule for every operationId
        lifespan=lifespan,
    )
    document_problem_media_type(app)
    app.state.rate_limit_store = InMemoryStore()  # one per app; lab 19 swaps in Redis
    register_error_handlers(app)
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
