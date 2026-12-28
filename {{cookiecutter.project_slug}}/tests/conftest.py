"""Fixtures shared by every test."""

from typing import TYPE_CHECKING, Final

import pytest
from fastapi.testclient import TestClient
from loguru import logger

from app.core.config import get_settings
from app.db.engine import get_engine, get_session_factory
from app.main import create_app
from tests.ports import free_port

if TYPE_CHECKING:
    from collections.abc import Iterator

pytest_plugins = ["tests.logs", "tests.postgres"]

URL_VARIABLE: Final = "{{ cookiecutter.__env_prefix }}DATABASE_URL"


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Run the async tests on asyncio, as the service does."""
    return "asyncio"


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Serve a fresh app to each test."""
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def log_messages() -> Iterator[list[str]]:
    """Collect the messages logged during the test.

    Creating an app reconfigures logging and drops this collector, so a test
    that serves the app asks for ``client`` before ``log_messages``.
    """
    messages: list[str] = []
    handler_id = logger.add(messages.append, format="{message}")
    yield messages
    logger.remove(handler_id)


def point_settings_at(
    monkeypatch: pytest.MonkeyPatch,
    url: str,
) -> Iterator[str]:
    """Make the settings, and so the engine, use the database of the URL."""
    monkeypatch.setenv(URL_VARIABLE, url)
    caches = (get_settings, get_engine, get_session_factory)
    for cache in caches:
        cache.cache_clear()
    yield url
    for cache in caches:
        cache.cache_clear()


@pytest.fixture
def configured_database(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
) -> Iterator[str]:
    """Point the settings at the test's own empty database."""
    yield from point_settings_at(monkeypatch, database_url)


@pytest.fixture
def migrated_database(
    monkeypatch: pytest.MonkeyPatch,
    migrated_database_url: str,
) -> Iterator[str]:
    """Point the settings at the test's own migrated database.

    The engine is closed by the app when it shuts down, so a test that uses
    the database asks for the app after this fixture.
    """
    yield from point_settings_at(monkeypatch, migrated_database_url)


@pytest.fixture
def unreachable_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Point the settings at a PostgreSQL that is down: a port nothing uses."""
    url = f"postgresql+psycopg://postgres:postgres@127.0.0.1:{free_port()}/db"
    yield from point_settings_at(monkeypatch, url)
