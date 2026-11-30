"""Stand-ins for services that would reach outside the process."""


class FakeEmailSender:
    """Keeps every message in a list instead of writing a file or talking to a mail server."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []

    async def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append({"to": to, "subject": subject, "body": body})


class FakeNotifier:
    """Keeps every notification in a list instead of calling the notification service."""

    def __init__(self) -> None:
        self.completed: list[tuple[str, str]] = []

    async def task_completed(self, user_email: str, task_title: str) -> bool:
        self.completed.append((user_email, task_title))
        return True
