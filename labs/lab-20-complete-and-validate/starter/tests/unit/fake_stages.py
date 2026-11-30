"""Stages that do nothing, fail, crash or get interrupted: what the runner is tested with."""

from scripts.validate import StageFailed


def passing() -> None:
    pass


def failing() -> None:
    raise StageFailed("the reason, in words")


def crashing() -> None:
    raise ZeroDivisionError("division by zero")


def interrupted() -> None:
    raise KeyboardInterrupt


def result_lines(output: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith(("PASS", "FAIL"))]
