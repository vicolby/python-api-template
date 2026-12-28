"""Settings, read from the environment."""

import functools
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Service settings, from variables prefixed ``{{ cookiecutter.__env_prefix }}``."""

    model_config = SettingsConfigDict(
        env_prefix="{{ cookiecutter.__env_prefix }}",
        frozen=True,
    )

    app_name: str = {{ cookiecutter.project_name | string_literal }}
    debug: bool = False

    log_level: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL",
    ] = "INFO"
    log_format: Literal["text", "json"] = "text"
    environment: str = "development"
    app_version: str = "0.1.0"

    otel_enabled: bool = False
    otel_endpoint: str = "http://localhost:4318/v1/traces"

    rates_url: str = "https://api.frankfurter.dev"
    rates_timeout: float = 5.0

    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://postgres:postgres@localhost:5432/postgres",
    )


@functools.cache
def get_settings() -> Settings:
    """Return the settings, read once per process."""
    return Settings()
