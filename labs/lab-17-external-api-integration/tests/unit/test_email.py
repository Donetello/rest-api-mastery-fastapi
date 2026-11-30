"""The e-mail service: the file outbox, and a sender that fails."""

import json
from pathlib import Path

import pytest

from app.services.email import OutboxEmailSender, send_welcome_email


class BrokenSender:
    async def send(self, to: str, subject: str, body: str) -> None:
        raise ConnectionError("mail server is down")


async def test_the_outbox_writes_one_json_file_per_message(tmp_path: Path):
    sender = OutboxEmailSender(str(tmp_path / "outbox"))

    await sender.send("a@example.com", "Hello", "First")
    await sender.send("b@example.com", "Hello", "Second")

    files = list((tmp_path / "outbox").glob("*.json"))
    messages = [json.loads(file.read_text(encoding="utf-8")) for file in files]
    assert sorted(message["to"] for message in messages) == ["a@example.com", "b@example.com"]
    assert set(messages[0]) == {"to", "subject", "body", "sent_at"}


async def test_a_failing_sender_is_logged_and_never_raised(caplog: pytest.LogCaptureFixture):
    await send_welcome_email(BrokenSender(), "a@example.com", "Ann")  # must not raise

    assert "welcome e-mail could not be sent" in caplog.text
