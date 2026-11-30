import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError

from app.api.v1.router import api_router
from app.config import get_settings
from app.db.base import Base
from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Task is registered on Base when the router imports it; lab 9 replaces this with migrations.
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


async def invalid_request(request: Request, exc: RequestValidationError) -> Response:
    # A 422 repeats the bad input; json.dumps escapes characters (lone surrogates) that the
    # default JSON response cannot encode, which would turn the 422 into a 500.
    body = json.dumps({"detail": jsonable_encoder(exc.errors())})
    return Response(body, status_code=422, media_type="application/json")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.add_exception_handler(RequestValidationError, invalid_request)
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
