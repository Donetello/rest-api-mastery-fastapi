from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Task Management API"
    environment: str = "local"
    api_port: int = 8000


@lru_cache
def get_settings() -> Settings:
    return Settings()
