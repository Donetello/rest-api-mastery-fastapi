"""Writing tasks as CSV. Plain functions, no background work: the lab's starter file."""

import csv
from collections.abc import Sequence
from datetime import date
from pathlib import Path

from app.models.task import Task

COLUMNS = [
    "id",
    "title",
    "description",
    "status",
    "priority",
    "due_date",
    "completed_at",
    "created_at",
    "updated_at",
]
FORMULA_STARTS = ("=", "+", "-", "@")  # a spreadsheet runs a cell that starts like this


def cell(value: object) -> str:
    text = "" if value is None else value.isoformat() if isinstance(value, date) else str(value)
    # A title like =HYPERLINK(...) would run as a formula when the CSV is opened in a spreadsheet.
    return "'" + text if text.startswith(FORMULA_STARTS) else text


def write_csv(path: Path, tasks: Sequence[Task]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        for task in tasks:
            writer.writerow([cell(getattr(task, column)) for column in COLUMNS])
