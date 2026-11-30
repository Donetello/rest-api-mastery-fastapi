from functools import lru_cache
from typing import Annotated, Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    # hide_input_in_errors: a rejected value (a too-short secret key) is not printed in the error.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    app_name: str = "Task Management API"
    environment: str = "local"
    api_port: int = 8000
    db_port: int = 5432
    notify_port: int = 8100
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
    notify_base_url: str = "http://127.0.0.1:8100"  # the notification service; see notify_port
    # Browser origins allowed to call the API, written in .env as a comma-separated list.
    cors_origins: Annotated[list[str], NoDecode] = []

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            value = [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
        if isinstance(value, list) and "*" in value:
            raise ValueError("list each origin exactly; a wildcard is not accepted")
        return value

    @field_validator("database_url")
    @classmethod
    def use_the_async_driver(cls, value: str | None) -> str | None:
        """Hosting services hand out postgres:// or postgresql:// URLs; this app needs asyncpg."""
        for plain in ("postgres://", "postgresql://"):
            if value is not None and value.startswith(plain):
                return "postgresql+asyncpg://" + value.removeprefix(plain)
        return value

    @model_validator(mode="after")
    def build_database_url(self) -> Self:
        if self.database_url is None:
            self.database_url = (
                f"postgresql+asyncpg://taskapi:taskapi@127.0.0.1:{self.db_port}/taskapi"
            )
        if "notify_base_url" not in self.model_fields_set:  # same pattern as the database URL
            self.notify_base_url = f"http://127.0.0.1:{self.notify_port}"
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
