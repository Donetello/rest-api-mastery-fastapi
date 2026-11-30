from typing import Literal

from pydantic import BaseModel

from app.schemas.task import TaskRead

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
