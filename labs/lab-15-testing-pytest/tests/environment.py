"""The settings the tests run with. conftest.py imports this before the application, because the
application reads its settings (and opens its database engine) when it is first imported.

Environment variables beat `.env`, so nothing from a developer's own `.env` can change a test.
"""

import os
import tempfile

from sqlalchemy.engine import make_url

TEST_DATABASE_NAME = "taskapi_test"

os.environ.update(
    {
        "APP_NAME": "Task API (tests)",
        "ENVIRONMENT": "test",  # also keeps the local-only /demo routes out of the app
        "SECRET_KEY": "test-only-secret-key-not-for-real-use-0000",  # fake; 32+ characters
        "ACCESS_TOKEN_SECONDS": "900",
        "REFRESH_TOKEN_DAYS": "7",
        "RATE_LIMIT_LOGIN": "5",
        "RATE_LIMIT_API": "30",
        "RATE_LIMIT_WINDOW_SECONDS": "60",
        "EXPORT_DELAY_SECONDS": "0",
        # A safety net: every test that writes files points these at its own tmp_path.
        "EXPORTS_DIR": tempfile.mkdtemp(prefix="taskapi-exports-"),
        "OUTBOX_DIR": tempfile.mkdtemp(prefix="taskapi-outbox-"),
    }
)
os.environ.pop("DATABASE_URL", None)  # settings then build the URL from DB_PORT, as the app does


def derive_test_database_url() -> str:
    """The developer database's URL with the database name replaced: same host, port and user."""
    from app.config import Settings  # imported here: SECRET_KEY above must be set first

    url = make_url(str(Settings().database_url)).set(database=TEST_DATABASE_NAME)
    return url.render_as_string(hide_password=False)


def require_test_database(url: str) -> None:
    """Refuse to go on if the URL names anything but a `*_test` database."""
    name = make_url(url).database or ""
    if not name.endswith("_test"):
        raise RuntimeError(
            f"Refusing to run the tests against database {name!r}: not a *_test name"
        )


TEST_DATABASE_URL = derive_test_database_url()
require_test_database(TEST_DATABASE_URL)
os.environ["DATABASE_URL"] = TEST_DATABASE_URL  # the app's own engine and Alembic both use it
