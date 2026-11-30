from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.task import reject_unstorable_text


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    full_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def lower_case_email(cls, email: str) -> str:
        return email.strip().lower()  # one person, one spelling: the unique constraint relies on it

    @field_validator("full_name", "password")
    @classmethod
    def no_unstorable_characters(cls, text: str) -> str | None:
        return reject_unstorable_text(text)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: str
    created_at: datetime
