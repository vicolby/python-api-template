"""Settings, read from the environment."""

import functools
from typing import Final, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

POOL_TIMEOUT: Final = 10.0
POOL_RECYCLE: Final = 1800
STATEMENT_TIMEOUT: Final = 30.0
READY_TIMEOUT: Final = 2.0
RATES_CONNECT_TIMEOUT: Final = 2.0
RATES_TIMEOUT: Final = 5.0
RATES_ATTEMPTS: Final = 3
RATES_BACKOFF: Final = 0.2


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
    otel_metrics_endpoint: str = "http://localhost:4318/v1/metrics"

    rates_url: str = "https://api.frankfurter.dev"
    # Seconds to open a connection to the rates API, and then to write to it,
    # read from it or wait for a free connection, in each attempt.
    rates_connect_timeout: float = Field(
        default=RATES_CONNECT_TIMEOUT,
        gt=0,
    )
    rates_timeout: float = Field(default=RATES_TIMEOUT, gt=0)
    # Requests to the rates API for one rate, the first included.
    rates_attempts: int = Field(default=RATES_ATTEMPTS, ge=1)
    # Seconds before the first retry: each retry waits twice as long as the
    # one before it, plus up to this much, at random.
    rates_backoff: float = Field(default=RATES_BACKOFF, gt=0)

    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://postgres:postgres@localhost:5432/postgres",
    )
    # Connections kept open, and extra ones opened under load.
    database_pool_size: int = Field(default=5, gt=0)
    database_max_overflow: int = Field(default=10, ge=0)
    # Seconds a request waits for a free connection before it fails.
    database_pool_timeout: float = Field(default=POOL_TIMEOUT, gt=0)
    # Seconds after which a connection is replaced, before a firewall or
    # the server closes it silently.
    database_pool_recycle: int = Field(default=POOL_RECYCLE, gt=0)
    # Seconds to open a connection to the server.
    database_connect_timeout: int = Field(default=5, gt=0)
    # Seconds PostgreSQL lets one statement run before it cancels it.
    database_statement_timeout: float = Field(default=STATEMENT_TIMEOUT, gt=0)
    # Seconds the readiness probe waits for the database to answer.
    ready_timeout: float = Field(default=READY_TIMEOUT, gt=0)


@functools.cache
def get_settings() -> Settings:
    """Return the settings, read once per process."""
    return Settings()
