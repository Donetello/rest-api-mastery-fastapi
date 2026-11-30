"""Logging for the whole application: one JSON object per line (or readable lines for local work).

Standard library only. Every line carries the id of the request it belongs to, taken from a
ContextVar that the request-id middleware sets, so a log line needs no id passed along.
"""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
user_id_var: ContextVar[int | None] = ContextVar(
    "user_id", default=None
)  # set once the user is known

# What the access log adds to a line, through `extra=` (see middleware.py). Nothing else is copied.
ACCESS_FIELDS = ("method", "path", "status", "duration_ms")
UVICORN_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        moment = datetime.fromtimestamp(record.created, UTC)
        line: dict[str, object] = {
            "timestamp": moment.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        for field in ACCESS_FIELDS:
            if hasattr(record, field):
                line[field] = getattr(record, field)
        if (user_id := user_id_var.get()) is not None:
            line["user_id"] = user_id
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)  # never fails on a value it cannot encode


class ConsoleFormatter(logging.Formatter):
    """2026-11-30 09:30:00 INFO  app.access  [4f2a...] GET /api/v1/tasks 200 3.1 ms"""

    def format(self, record: logging.LogRecord) -> str:
        moment = datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S")
        request_id = request_id_var.get() or "-"
        line = f"{moment} {record.levelname:<7} {record.name} [{request_id}] {record.getMessage()}"
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


class AbandonedLookupFilter(logging.Filter):
    """Drop asyncio's complaint about a DNS lookup that a timeout of ours gave up on.

    When the Redis container is gone its name no longer resolves, our 0.5 s timeout ends the
    wait, and the lookup then fails on its own with nobody left to read the error. The
    warning we log about Redis is the news; this line is noise.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        return not ("never retrieved" in message and "gaierror" in message)


def configure_logging(fmt: str) -> None:
    """Send every log line, uvicorn's included, through one formatter on standard error."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(ConsoleFormatter() if fmt == "console" else JsonFormatter())
    root = logging.getLogger()
    for old in [h for h in root.handlers if getattr(h, "configured_by_app", False)]:
        root.removeHandler(old)  # calling this twice must not print every line twice
    handler.configured_by_app = True  # type: ignore[attr-defined]
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    for name in UVICORN_LOGGERS:  # uvicorn installs its own handlers: hand its lines to the root
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = name != "uvicorn.access"
    # Our access log replaces uvicorn's: with no handler and no propagation it is not even built.
    asyncio_logger = logging.getLogger("asyncio")
    if not any(isinstance(f, AbandonedLookupFilter) for f in asyncio_logger.filters):
        asyncio_logger.addFilter(AbandonedLookupFilter())
