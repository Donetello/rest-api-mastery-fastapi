"""What get_session runs after the commit: in that order, and never for a failed request."""

from app.db.session import commit_then_run_hooks


class RecordingSession:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.info: dict = {}

    async def commit(self) -> None:
        self.events.append("commit")


async def test_hooks_run_after_the_commit_and_only_once():
    session = RecordingSession()

    async def hook() -> None:
        session.events.append("hook")

    session.info["after_commit"] = [hook, hook]

    await commit_then_run_hooks(session)  # type: ignore[arg-type]
    await commit_then_run_hooks(session)  # type: ignore[arg-type]

    assert session.events == ["commit", "hook", "hook", "commit"]  # the second commit has no hooks
