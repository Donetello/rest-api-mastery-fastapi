"""A stand-in for somebody else's API: a notification service we do not own.

It keeps what it receives in memory. `/_control` exists so a lesson can make it misbehave on
purpose: fail the next N calls (with 503, or with `fail_status`) or answer slowly. Nothing here
is part of the Task API, and nothing in this lab calls the public internet.
"""

import asyncio

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Notification service (a stand-in)")


class Notification(BaseModel):
    user_email: str = Field(min_length=3, max_length=320)
    message: str = Field(min_length=1, max_length=500)


class Control(BaseModel):
    reset: bool = False  # clears the settings, the counter and the received list first
    fail_next: int | None = Field(default=None, ge=0, le=1000)  # fail the next N calls
    fail_status: int | None = Field(default=None, ge=400, le=599)  # which error; 503 when not given
    delay_ms: int | None = Field(default=None, ge=0, le=30_000)  # wait this long before answering


class State:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.received: list[dict[str, str]] = []
        self.calls = 0  # every POST /notifications that arrived, failed or not
        self.fail_next = 0
        self.fail_status = 503
        self.delay_ms = 0
        self.generation = getattr(self, "generation", 0) + 1  # a slow call from before is forgotten

    def summary(self) -> dict[str, int]:
        return {
            "calls": self.calls,
            "received": len(self.received),
            "fail_next": self.fail_next,
            "fail_status": self.fail_status,
            "delay_ms": self.delay_ms,
        }


state = State()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/notifications", status_code=202)
async def receive(notification: Notification) -> dict[str, str]:
    state.calls += 1
    if state.fail_next > 0:
        state.fail_next -= 1
        raise HTTPException(state.fail_status, "the service is failing on purpose")
    generation = state.generation
    await asyncio.sleep(state.delay_ms / 1000)
    if generation == state.generation:  # a reset while we slept means nobody wants this any more
        state.received.append(notification.model_dump())
    return {"status": "accepted"}


@app.get("/notifications")
async def received() -> list[dict[str, str]]:
    return state.received


@app.get("/_control")
async def read_control() -> dict[str, int]:
    return state.summary()


@app.post("/_control")
async def control(settings: Control) -> dict[str, int]:
    if settings.reset:
        state.reset()
    if settings.fail_next is not None:
        state.fail_next = settings.fail_next
    if settings.fail_status is not None:
        state.fail_status = settings.fail_status
    if settings.delay_ms is not None:
        state.delay_ms = settings.delay_ms
    return state.summary()
