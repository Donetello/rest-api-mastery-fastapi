from functools import lru_cache
from typing import Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # hide_input_in_errors: a rejected value (a too-short secret key) is not printed in the error.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_name: str = "Task Management API"
    environment: str = "local"
    api_port: int = 8000
    db_port: int = 5432
    database_url: str | None = None
    secret_key: str = Field(min_length=32)  # no default: the app refuses to start without one
    access_token_minutes: int = 15
    access_token_seconds: int | None = None  # overrides the minutes, for a short-lived demo token
    refresh_token_days: int = 7

    @model_validator(mode="after")
    def build_database_url(self) -> Self:
        if self.database_url is None:
            self.database_url = (
                f"postgresql+asyncpg://taskapi:taskapi@localhost:{self.db_port}/taskapi"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
