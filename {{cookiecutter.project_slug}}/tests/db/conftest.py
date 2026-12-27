"""Fixtures for the database tests."""

from typing import TYPE_CHECKING

import pytest

from app.core.config import get_settings
from app.db.engine import get_engine, get_session_factory

if TYPE_CHECKING:
    from collections.abc import Iterator

URL_VARIABLE = "{{ cookiecutter.__env_prefix }}DATABASE_URL"


@pytest.fixture
def in_memory_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Point the settings at a fresh in-memory SQLite database."""
    monkeypatch.setenv(URL_VARIABLE, "sqlite://")
    caches = (get_settings, get_engine, get_session_factory)
    for cache in caches:
        cache.cache_clear()
    yield
    for cache in caches:
        cache.cache_clear()
