"""The pool of the engine the service works with, from the settings."""

import dataclasses
from types import MappingProxyType
from typing import Any, Final

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import get_settings
from app.db import engine as engine_module
from app.db.engine import create_async_db_engine

URL = "postgresql+psycopg://user:secret@db.invalid:5432/app"
PREFIX = "{{ cookiecutter.__env_prefix }}DATABASE_"
DEFAULTS: Final = MappingProxyType(
    {
        "pool_pre_ping": True,
        "hide_parameters": True,
        "pool_size": 5,
        "max_overflow": 10,
        "pool_timeout": 10.0,
        "pool_recycle": 1800,
        "connect_args": {
            "connect_timeout": 5,
            "options": "-c statement_timeout=30000",
        },
    }
)
CHANGED: Final = MappingProxyType(
    {
        "POOL_SIZE": "3",
        "MAX_OVERFLOW": "0",
        "POOL_TIMEOUT": "1.5",
        "POOL_RECYCLE": "60",
        "CONNECT_TIMEOUT": "2",
        "STATEMENT_TIMEOUT": "0.25",
    }
)
CHANGED_OPTIONS: Final = MappingProxyType(
    {
        "pool_size": 3,
        "max_overflow": 0,
        "pool_timeout": 1.5,
        "pool_recycle": 60,
        "connect_args": {
            "connect_timeout": 2,
            "options": "-c statement_timeout=250",
        },
    }
)


@dataclasses.dataclass
class EngineSpy:
    """Builds the engines as SQLAlchemy does, and keeps how it was asked to."""

    options: dict[str, Any] = dataclasses.field(default_factory=dict)

    def __call__(self, url: str, **options: Any) -> AsyncEngine:  # noqa: ANN401
        """Remember the options, and build the engine."""
        self.options = options
        return create_async_engine(url, **options)


@pytest.fixture(autouse=True)
def _fresh_settings() -> None:
    """Read the settings again, with the variables of the test."""
    get_settings.cache_clear()


@pytest.fixture
def spy(monkeypatch: pytest.MonkeyPatch) -> EngineSpy:
    """Watch the options the service builds its engine with."""
    watcher = EngineSpy()
    monkeypatch.setattr(engine_module, "create_async_engine", watcher)
    return watcher


def test_the_pool_has_sensible_defaults(spy: EngineSpy) -> None:
    """A few connections, a wait that ends, and connections that are renewed."""
    create_async_db_engine(URL)

    assert spy.options == DEFAULTS


def test_the_pool_follows_the_settings(
    monkeypatch: pytest.MonkeyPatch,
    spy: EngineSpy,
) -> None:
    """Each pool and timeout setting is read from its variable."""
    for name, setting in CHANGED.items():
        monkeypatch.setenv(f"{PREFIX}{name}", setting)
    get_settings.cache_clear()

    engine = create_async_db_engine(URL)

    assert spy.options == DEFAULTS | CHANGED_OPTIONS
    assert engine.sync_engine.pool.size() == int(CHANGED["POOL_SIZE"])  # type: ignore[attr-defined]
