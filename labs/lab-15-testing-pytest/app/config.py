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
    access_token_seconds: int | None = Field(default=None, gt=0)  # overrides the minutes (demo)
    refresh_token_days: int = 7
    rate_limit_login: int = Field(default=5, gt=0)  # login attempts per IP address per window
    rate_limit_api: int = Field(default=100, gt=0)  # /tasks requests per user per window
    rate_limit_window_seconds: int = Field(default=60, gt=0)
    exports_dir: str = "exports"  # where finished CSV files are written
    outbox_dir: str = "outbox"  # where the development e-mail sender writes its messages
    export_delay_seconds: float = Field(default=0, ge=0)  # pretend the export is slow (demo)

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
