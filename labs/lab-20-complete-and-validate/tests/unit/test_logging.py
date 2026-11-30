"""The two log formats: one JSON object per line, or one readable line."""

import json
import logging
import sys

from app.core.logging import (
    ConsoleFormatter,
    JsonFormatter,
    configure_logging,
    request_id_var,
    user_id_var,
)


def record(message: str = "hello world", **extra: object) -> logging.LogRecord:
    made = logging.LogRecord("app.test", logging.WARNING, __file__, 1, message, None, None)
    made.__dict__.update(extra)
    return made


def test_a_json_line_has_the_standard_fields_and_the_request_id():
    token = request_id_var.set("req-123")
    try:
        line = JsonFormatter().format(record())
    finally:
        request_id_var.reset(token)

    assert "\n" not in line
    parsed = json.loads(line)
    assert parsed["message"] == "hello world" and parsed["level"] == "WARNING"
    assert parsed["logger"] == "app.test" and parsed["request_id"] == "req-123"
    assert parsed["timestamp"].endswith("Z") and "T" in parsed["timestamp"]
    assert "user_id" not in parsed and "method" not in parsed


def test_access_fields_and_the_user_are_added_when_known():
    token = user_id_var.set(42)
    try:
        parsed = json.loads(
            JsonFormatter().format(
                record("x", method="GET", path="/p", status=200, duration_ms=1.5)
            )
        )
    finally:
        user_id_var.reset(token)

    fields = (parsed["method"], parsed["path"], parsed["status"], parsed["duration_ms"])
    assert fields == ("GET", "/p", 200, 1.5) and parsed["user_id"] == 42


def test_nothing_else_on_a_record_is_copied_into_the_line():
    parsed = json.loads(JsonFormatter().format(record("x", password="hunter2", headers={"a": "b"})))

    assert "hunter2" not in json.dumps(parsed) and "headers" not in parsed


def test_an_exception_becomes_a_field_not_extra_lines():
    try:
        raise ValueError("boom")
    except ValueError:
        made = logging.LogRecord(
            "app.test", logging.ERROR, __file__, 1, "failed", None, sys.exc_info()
        )

    line = JsonFormatter().format(made)

    assert "\n" not in line and "ValueError: boom" in json.loads(line)["exception"]


def test_the_console_format_is_one_readable_line_with_the_request_id():
    token = request_id_var.set("req-9")
    try:
        line = ConsoleFormatter().format(record())
    finally:
        request_id_var.reset(token)

    assert line.endswith("app.test [req-9] hello world") and "WARNING" in line


def test_asyncios_complaint_about_an_abandoned_dns_lookup_is_dropped():
    configure_logging("json")
    noise = record("Future exception was never retrieved: <exception=gaierror(-2, 'x')>")
    other = record("Future exception was never retrieved: <exception=KeyError()>")

    keep = [r for r in (noise, other) if logging.getLogger("asyncio").filter(r)]

    assert keep == [other]  # a different lost exception is still reported


def installed_handlers() -> list[logging.Handler]:
    return [h for h in logging.getLogger().handlers if getattr(h, "configured_by_app", False)]


def test_configure_logging_is_idempotent_and_takes_over_uvicorns_loggers():
    uvicorn = logging.getLogger("uvicorn.error")
    uvicorn.addHandler(logging.NullHandler())

    configure_logging("json")
    configure_logging("console")

    (handler,) = installed_handlers()
    assert isinstance(handler.formatter, ConsoleFormatter)
    assert uvicorn.handlers == [] and uvicorn.propagate  # its lines now go through our handler
    assert logging.getLogger("uvicorn.access").propagate is False  # replaced by our access log
    configure_logging("json")
