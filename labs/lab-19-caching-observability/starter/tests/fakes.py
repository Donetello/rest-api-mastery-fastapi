"""Stand-ins for services that would reach outside the process."""

from urllib.parse import parse_qsl, urlencode


class FakeEmailSender:
    """Keeps every message in a list instead of writing a file or talking to a mail server."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []

    async def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append({"to": to, "subject": subject, "body": body})


class FakeTaskCache:
    """The same four methods as TaskCache, over a dictionary: no Redis, no expiry."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled = enabled
        self.entries: dict[str, str] = {}
        self.versions: dict[int, int] = {}
        self.invalidated: list[int] = []  # the user ids whose pages were forgotten, in order

    async def key_for(self, user_id: int, path: str, query: str) -> str | None:
        if not self.enabled:
            return None
        query = urlencode(sorted(parse_qsl(query)))
        return f"tasks:{user_id}:v{self.versions.get(user_id, 0)}:{path}?{query}"

    async def get(self, key: str | None) -> str | None:
        return self.entries.get(key) if key is not None else None

    async def set(self, key: str | None, value: str) -> None:
        if key is not None:
            self.entries[key] = value

    async def invalidate_user(self, user_id: int) -> None:
        self.versions[user_id] = self.versions.get(user_id, 0) + 1
        self.invalidated.append(user_id)


class FakeRedis:
    """Answers PING, or does not, the way a Redis that is up or down would."""

    def __init__(self, up: bool = True) -> None:
        self.up = up

    async def ping(self) -> bool:
        if not self.up:
            raise ConnectionError("Redis is down")
        return True


class FakeNotifier:
    """Keeps every notification in a list instead of calling the notification service."""

    def __init__(self) -> None:
        self.completed: list[tuple[str, str]] = []

    async def task_completed(self, user_email: str, task_title: str) -> bool:
        self.completed.append((user_email, task_title))
        return True
