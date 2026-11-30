import asyncio
import time

from fastapi import APIRouter

router = APIRouter(prefix="/demo", include_in_schema=False)


@router.get("/slow/sync")
def slow_sync() -> dict[str, str]:
    time.sleep(1)  # a plain def: FastAPI runs it in a worker thread
    return {"mode": "sync", "slept": "1 second"}


@router.get("/slow/async")
async def slow_async() -> dict[str, str]:
    await asyncio.sleep(1)  # waiting politely: the event loop serves others meanwhile
    return {"mode": "async", "slept": "1 second"}


@router.get("/slow/blocking")
async def slow_blocking() -> dict[str, str]:
    time.sleep(1)  # the mistake: blocks the event loop, so every other request waits
    return {"mode": "blocking", "slept": "1 second"}


@router.get("/boom")
async def boom() -> None:
    raise RuntimeError("secret detail")  # unplanned: the client must never see this text
