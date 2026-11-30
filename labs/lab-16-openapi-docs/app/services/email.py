"""Sending e-mail. Here each message is written to a file; a real sender would talk to SMTP."""

import asyncio
import json
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from app.config import get_settings

logger = logging.getLogger("app.email")


class EmailSender(Protocol):
    """What the application needs from an e-mail service, so a real one can replace the outbox."""

    async def send(self, to: str, subject: str, body: str) -> None: ...


class OutboxEmailSender:
    """Writes one JSON file per message into a folder instead of sending it."""

    def __init__(self, outbox_dir: str) -> None:
        self.outbox = Path(outbox_dir)

    async def send(self, to: str, subject: str, body: str) -> None:
        sent_at = datetime.now(UTC).isoformat()
        message = {"to": to, "subject": subject, "body": body, "sent_at": sent_at}
        await asyncio.to_thread(self.write, f"{uuid.uuid4().hex}.json", message)

    def write(self, file_name: str, message: dict[str, str]) -> None:
        self.outbox.mkdir(parents=True, exist_ok=True)
        (self.outbox / file_name).write_text(json.dumps(message, indent=2), encoding="utf-8")


def get_email_sender() -> EmailSender:
    return OutboxEmailSender(get_settings().outbox_dir)


async def send_welcome_email(sender: EmailSender, to: str, full_name: str) -> None:
    """Runs after the response. A failure is logged and goes no further: the account exists."""
    try:
        body = f"Hello {full_name}, your account is ready."
        await sender.send(to, "Welcome to the Task API", body)
    except Exception:
        logger.exception("The welcome e-mail could not be sent")
