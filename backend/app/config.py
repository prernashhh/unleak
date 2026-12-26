"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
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
    console_auth: Literal["local", "google"] = "local"
    console_origin: str = "http://localhost:5173"
    google_redirect_uri: str = "http://localhost:8000/api/v1/auth/google/callback"
    google_client_id: str = Field(default="", validation_alias="GOOGLE_CLIENT_ID", repr=False, exclude=True)
    google_client_secret: SecretStr = Field(
        default=SecretStr(""), validation_alias="GOOGLE_CLIENT_SECRET", repr=False, exclude=True
    )
    console_docker_bridge: bool = False
    password_auth_enabled: bool = False
    email_enabled: bool = False
    email_from: str = Field(default="", repr=False)
    resend_api_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="RESEND_API_KEY", repr=False, exclude=True
    )
    default_workspace_name: str = "Local Default"
    default_workspace_slug: str = "local-default"
    default_provider: Literal["mock", "groq"] = "mock"
    external_forwarding_enabled: bool = False
    default_model: str = "mock-echo-v1"
    provider_timeout_seconds: float = Field(default=30, gt=0, allow_inf_nan=False)
    injection_timeout_seconds: float = Field(default=5, gt=0, allow_inf_nan=False)
    injection_concurrency: int = Field(default=1, ge=1, le=4)
    max_request_bytes: int = Field(default=262144, gt=0)
    max_messages: int = Field(default=64, gt=0)
    max_content_chars: int = Field(default=16384, gt=0)
    database_url: str = Field(
        default="postgresql+psycopg://sieve:sieve@127.0.0.1:5435/sieve",
        validation_alias=AliasChoices("SIEVE_DATABASE_URL", "DATABASE_URL"),
        repr=False,
    )
    db_echo: bool = False
    gateway_key_pepper: SecretStr = Field(default=SecretStr(""), repr=False)
    console_session_pepper: SecretStr = Field(default=SecretStr(""), repr=False, exclude=True)
    groq_api_key: SecretStr = Field(
        default=SecretStr(""), validation_alias="GROQ_API_KEY", repr=False, exclude=True
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
