"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed runtime settings for the Sieve backend."""

    model_config = SettingsConfigDict(
        env_prefix="SIEVE_",
        env_file=(".env", str(_REPO_ROOT / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Sieve"
    app_version: str = "0.1.0"
    env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    console_local_only: bool = True
    default_workspace_name: str = "Local Default"
    default_workspace_slug: str = "local-default"
    default_provider: Literal["mock", "groq"] = "mock"
    default_model: str = "mock-echo-v1"
    database_url: str = Field(
        default="postgresql+psycopg://sieve:sieve@127.0.0.1:5435/sieve",
        validation_alias=AliasChoices("SIEVE_DATABASE_URL", "DATABASE_URL"),
        repr=False,
    )
    db_echo: bool = False


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
