"""Settings, read from the environment."""

import functools
import re
from typing import Annotated, Final, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

POOL_TIMEOUT: Final = 10.0
POOL_RECYCLE: Final = 1800
STATEMENT_TIMEOUT: Final = 30.0
READY_TIMEOUT: Final = 2.0
RATES_CONNECT_TIMEOUT: Final = 2.0
RATES_TIMEOUT: Final = 5.0
RATES_ATTEMPTS: Final = 3
RATES_BACKOFF: Final = 0.2
CORS_MAX_AGE: Final = 600
HSTS_MAX_AGE: Final = 31_536_000
MAX_BODY_BYTES: Final = 1_048_576
# The environments where the service is not served over HTTPS by default.
LOCAL_ENVIRONMENTS: Final = frozenset(("development", "local", "test"))
# What a browser sends as ``Origin``: a scheme, a host and maybe a port.
ORIGIN: Final = re.compile(r"https?://[^/\s?#]+")
ALL_ORIGINS: Final = "*"

# A list read from one variable, as ``a,b`` rather than as JSON.
CommaSeparated = Annotated[tuple[str, ...], NoDecode]


def split_commas(raw: object) -> object:
    """Turn ``a, b`` into its parts, leaving any other value as it is."""
    if not isinstance(raw, str):
        return raw
    parts = (part.strip() for part in raw.split(","))
    return tuple(part for part in parts if part)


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
    # Base delay and maximum additive jitter; see app/services/retry.py.
    rates_backoff: float = Field(default=RATES_BACKOFF, gt=0)

    # Origins a browser may call the API from, such as
    # ``https://app.example.com``. None by default: CORS is off until set.
    cors_allowed_origins: CommaSeparated = ()
    cors_allowed_methods: CommaSeparated = (
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
    )
    cors_allowed_headers: CommaSeparated = (
        "Authorization",
        "Content-Type",
        "X-Request-ID",
    )
    # Response headers a browser lets a page read, beyond the safelisted.
    cors_expose_headers: CommaSeparated = ("X-Request-ID",)
    # Cookies and authorization on cross-origin calls; never with ``*``.
    cors_allow_credentials: bool = False
    # Seconds a browser may keep the answer to a preflight.
    cors_max_age: int = Field(default=CORS_MAX_AGE, ge=0)

    # ``Strict-Transport-Security``: unset, it is sent unless the
    # environment is a local one; set it to force it on or off.
    hsts_enabled: bool | None = None
    hsts_max_age: int = Field(default=HSTS_MAX_AGE, gt=0)

    # Bytes of a request body the service reads before it answers 413.
    max_body_bytes: int = Field(default=MAX_BODY_BYTES, gt=0)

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

    @field_validator(
        "cors_allowed_origins",
        "cors_allowed_methods",
        "cors_allowed_headers",
        "cors_expose_headers",
        mode="before",
    )
    @classmethod
    def read_comma_separated(cls, raw: object) -> object:
        """Read a list from a variable as ``a,b``."""
        return split_commas(raw)

    @field_validator("cors_allowed_origins")
    @classmethod
    def check_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        """Refuse an origin a browser would never send, such as a path."""
        for origin in origins:
            if origin != ALL_ORIGINS and not ORIGIN.fullmatch(origin):
                message = (
                    f"{origin!r} is not an origin: write a scheme, a host "
                    "and maybe a port, such as https://app.example.com"
                )
                raise ValueError(message)
        return origins

    @model_validator(mode="after")
    def refuse_credentials_for_all_origins(self) -> Self:
        """Refuse cookies for every origin: any site could then use them."""
        if self.cors_allow_credentials and ALL_ORIGINS in (
            self.cors_allowed_origins
        ):
            message = "CORS credentials need listed origins, not *"
            raise ValueError(message)
        return self

    @property
    def hsts_active(self) -> bool:
        """Say whether responses carry ``Strict-Transport-Security``."""
        if self.hsts_enabled is None:
            return self.environment.lower() not in LOCAL_ENVIRONMENTS
        return self.hsts_enabled


@functools.cache
def get_settings() -> Settings:
    """Return the settings, read once per process."""
    return Settings()
