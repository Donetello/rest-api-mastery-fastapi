from functools import lru_cache
from typing import Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Task Management API"
    environment: str = "local"
    api_port: int = 8000
    db_port: int = 5432
    database_url: str | None = None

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
