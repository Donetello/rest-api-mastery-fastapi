import asyncio
import time
from typing import Literal

from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

router = APIRouter(prefix="/demo", include_in_schema=False)


def sync_sleep() -> None:
    """A plain def: FastAPI would run it in a worker thread, as this route does by hand."""
    time.sleep(1)


@router.get("/slow")
async def slow(mode: Literal["sync", "async", "blocking"]) -> dict[str, str]:
    if mode == "sync":
        await run_in_threadpool(sync_sleep)
    elif mode == "async":
        await asyncio.sleep(1)
    else:
        time.sleep(1)  # the mistake: blocks the event loop, so every other request waits
    return {"mode": mode, "slept": "1 second"}
