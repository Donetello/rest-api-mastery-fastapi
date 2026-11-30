"""Telling the notification service that a task is done, without ever hurting our own API."""

import asyncio
import logging

import httpx

logger = logging.getLogger("app.notifications")

# httpx limits each phase on its own and has no total: ATTEMPT_SECONDS caps a whole attempt.
TIMEOUT = httpx.Timeout(connect=0.5, read=1.5, write=0.5, pool=0.5)
ATTEMPT_SECONDS = 2.0
BACKOFF_SECONDS = (0.2, 0.4)  # the pauses between attempt 1 and 2, and between 2 and 3


class NotificationClient:
    """One shared HTTP client for the whole app. Its methods never raise: nobody waits for them."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def task_completed(self, user_email: str, task_title: str) -> bool:
        body = {"user_email": user_email, "message": f'Task "{task_title}" is done'}
        try:
            return await self.deliver(body)
        except Exception:
            logger.exception("Notification failed unexpectedly")  # the body is never logged
            return False

    async def deliver(self, body: dict[str, str]) -> bool:
        attempts = len(BACKOFF_SECONDS) + 1
        for attempt in range(1, attempts + 1):
            try:
                async with asyncio.timeout(ATTEMPT_SECONDS):
                    response = await self.http.post("/notifications", json=body)
            except (httpx.TimeoutException, httpx.NetworkError, TimeoutError) as error:
                reason = type(error).__name__  # timeouts and connection errors: worth another go
            else:
                if response.is_success:
                    return True
                reason = f"status {response.status_code}"
                if response.status_code < 500:  # a 4xx says our request is wrong; it will be again
                    logger.error("Notification rejected (%s); not retrying", reason)
                    return False
            logger.warning("Notification attempt %d of %d failed (%s)", attempt, attempts, reason)
            if attempt < attempts:
                await asyncio.sleep(BACKOFF_SECONDS[attempt - 1])
        logger.error("Notification given up after %d attempts (%s)", attempts, reason)
        return False
