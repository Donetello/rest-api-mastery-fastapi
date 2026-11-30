from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.task import TaskPriority, TaskRead, TaskStatus

# The only sort values: a field name, "-" in front for descending. Anything else is a 422.
TaskSort = Literal[
    "created_at",
    "-created_at",
    "due_date",
    "-due_date",
    "priority",
    "-priority",
    "title",
    "-title",
]


class Page[T](BaseModel):
    items: list[T]
    total: int  # how many rows match the filters, whatever the limit is
    limit: int
    offset: int


class TaskPage(Page[TaskRead]):
    """The same page, under the name the contract (lab 3) gives it in the documentation."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "items": [
                        {
                            "id": 42,
                            "title": "Write the lesson",
                            "description": "Two examples, one diff.",
                            "status": "in_progress",
                            "priority": "high",
                            "due_date": "2027-01-15",
                            "completed_at": None,
                            "owner_id": 1,
                            "created_at": "2026-11-29T09:30:00Z",
                            "updated_at": "2026-11-29T09:45:00Z",
                        }
                    ],
                    "total": 1,
                    "limit": 20,
                    "offset": 0,
                }
            ]
        }
    )


class TaskQuery(BaseModel):  # the query string of GET /tasks
    model_config = ConfigDict(extra="forbid")  # a parameter that is not listed here is a 422

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=2_147_483_647)  # fits the database's integer
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_before: date | None = None  # on or before this day
    due_after: date | None = None  # on or after this day
    sort: TaskSort = "-created_at"


class ProblemField(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"field": "title", "message": "must not be blank"}]}
    )

    field: str
    message: str


class Problem(BaseModel):
    """An RFC 9457 problem document: what every error answer of this API looks like."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "type": "https://taskapi.example/problems/validation-error",
                    "title": "Unprocessable Content",
                    "status": 422,
                    "detail": "The request did not pass validation.",
                    "instance": "/api/v1/tasks",
                    "errors": [{"field": "title", "message": "must not be blank"}],
                }
            ]
        }
    )

    type: str = Field(description="A URI that names the kind of problem.")
    title: str
    status: int
    detail: str
    instance: str = Field(description="The path of the request that failed.")
    errors: list[ProblemField] | None = Field(
        default=None, description="Present on validation failures, one entry per bad field."
    )


class HealthStatus(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "ok"}]})

    status: str
