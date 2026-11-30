from datetime import UTC, date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TaskStatus(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class TaskPriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


def clean_title(title: str) -> str:
    title = title.strip()
    if not title:
        raise ValueError("title must not be blank")
    return title


def reject_unstorable_text(text: str | None) -> str | None:
    """PostgreSQL cannot store NUL or lone surrogates: answer 422 here, not 500 later."""
    if text is None:
        return text
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("must not contain invalid characters") from None
    if "\x00" in text:
        raise ValueError("must not contain the NUL character")
    return text


class TaskCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "title": "Write the lesson",
                    "description": "Two examples, one diff.",
                    "priority": "high",
                    "due_date": "2027-01-15",
                }
            ]
        },
    )

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, title: str) -> str:
        return clean_title(title)

    @field_validator("title", "description")
    @classmethod
    def no_unstorable_characters(cls, text: str | None) -> str | None:
        return reject_unstorable_text(text)

    @field_validator("due_date")
    @classmethod
    def due_date_not_in_past(cls, due_date: date | None) -> date | None:
        if due_date is not None and due_date < datetime.now(UTC).date():
            raise ValueError("due_date must not be in the past")
        return due_date


class TaskReplace(TaskCreate):
    """Same fields and rules as TaskCreate; the route decides what happens to them."""


class TaskUpdate(BaseModel):
    """PATCH body: every field is optional, and "not sent" is different from null."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"status": "done"}]},
    )

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: date | None = None

    @field_validator("title", "status", "priority")
    @classmethod
    def cannot_be_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("cannot be null; leave the field out to keep it")
        return value

    @field_validator("title")
    @classmethod
    def strip_title(cls, title: str) -> str:
        return clean_title(title)

    @field_validator("title", "description")
    @classmethod
    def no_unstorable_characters(cls, text: str | None) -> str | None:
        return reject_unstorable_text(text)


class TaskRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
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
            ]
        },
    )

    id: int
    title: str
    description: str | None
    status: TaskStatus
    priority: TaskPriority
    due_date: date | None
    completed_at: datetime | None
    owner_id: int
    created_at: datetime
    updated_at: datetime
