from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.task import TaskPriority, TaskRead, TaskStatus

# The only sort values: a field name, "-" in front for descending. Anything else is a 422.
TaskSort = Literal[
    "created_at", "-created_at", "due_date", "-due_date",
    "priority", "-priority", "title", "-title",
]


class Page[T](BaseModel):
    items: list[T]
    total: int  # how many rows match the filters, whatever the limit is
    limit: int
    offset: int


class TaskPage(Page[TaskRead]):
    """The same page, under the name the contract (lab 3) gives it in the documentation."""


class TaskQuery(BaseModel):
    """The query string of GET /tasks. A parameter that is not listed here is a 422."""

    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=2_147_483_647)  # fits the database's integer
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_before: date | None = None  # on or before this day
    due_after: date | None = None  # on or after this day
    sort: TaskSort = "-created_at"
