"""Settings, read from the environment."""

import functools
import re
from types import MappingProxyType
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
RATE_LIMIT_REQUESTS: Final = 100
RATE_LIMIT_WINDOW: Final = 60
RATE_LIMIT_CLIENTS: Final = 10_000
# What a browser sends as ``Origin``: a scheme, a lowercase host and maybe
# a port, with no user, path or wildcard.
ORIGIN: Final = re.compile(
    r"(?P<scheme>https?)://(?:[a-z0-9_-]+(?:\.[a-z0-9_-]+)*|\[[0-9a-f:.]+\])"
    r"(?::(?P<port>[1-9][0-9]{0,4}))?",
)
# A browser leaves out the port of its scheme.
DEFAULT_PORTS: Final = MappingProxyType({"http": "80", "https": "443"})
MAX_PORT: Final = 65_535
ALL_ORIGINS: Final = "*"

# A list read from one variable, as ``a,b`` rather than as JSON.
CommaSeparated = Annotated[tuple[str, ...], NoDecode]


def split_commas(raw: object) -> object:
    """Turn ``a, b`` into its parts, leaving any other value as it is."""
    if not isinstance(raw, str):
        return raw
    parts = (part.strip() for part in raw.split(","))
    return tuple(part for part in parts if part)


def is_origin(text: str) -> bool:
    """Say whether a browser could send the text as its ``Origin``."""
    origin = ORIGIN.fullmatch(text)
    if origin is None:
        return False
    port = origin["port"]
    if port is None:
        return True
    return port != DEFAULT_PORTS[origin["scheme"]] and int(port) <= MAX_PORT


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
    cors_expose_headers: CommaSeparated = ("X-Request-ID", "Retry-After")
    # Cookies and authorization on cross-origin calls; never with ``*``.
    cors_allow_credentials: bool = False
    # Seconds a browser may keep the answer to a preflight.
    cors_max_age: int = Field(default=CORS_MAX_AGE, ge=0)

    # ``Strict-Transport-Security``; off for a service never served over
    # HTTPS, since browsers ignore it over plain HTTP anyway.
    hsts_enabled: bool = True
    hsts_max_age: int = Field(default=HSTS_MAX_AGE, ge=0)

    # A per-process limit on the requests of each client; see
    # app/core/rate_limit.py. Off by default: behind a proxy it needs the
    # header that carries the client's address, or every client shares one.
    rate_limit_enabled: bool = False
    # Requests a client may make in one window, and the window in seconds.
    rate_limit_requests: int = Field(default=RATE_LIMIT_REQUESTS, ge=1)
    rate_limit_window: int = Field(default=RATE_LIMIT_WINDOW, ge=1)
    # The header a trusted proxy sets to the client's address, such as
    # ``X-Forwarded-For``. None by default: the address of the connection.
    rate_limit_proxy_header: str | None = None
    # Clients whose count is kept: the bound on the memory of the limiter.
    rate_limit_max_clients: int = Field(default=RATE_LIMIT_CLIENTS, ge=1)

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
            if origin != ALL_ORIGINS and not is_origin(origin):
                message = (
                    f"{origin!r} is not an origin: write a scheme, a "
                    "lowercase host and maybe a port other than the "
                    "default, such as https://app.example.com"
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


@functools.cache
def get_settings() -> Settings:
    """Return the settings, read once per process."""
    return Settings()
