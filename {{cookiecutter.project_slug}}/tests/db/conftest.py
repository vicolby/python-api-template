"""Fixtures for the database tests."""

from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text

from app.core.config import get_settings
from app.db.engine import create_db_engine, get_engine, get_session_factory

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from sqlalchemy import Engine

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


@pytest.fixture(
    params=[
        "sqlite://",
        "sqlite:///",
        "sqlite:///:memory:",
        "sqlite+pysqlite:///:memory:",
        "file",
    ],
)
def sqlite_engine(
    request: pytest.FixtureRequest,
    tmp_path: Path,
) -> Iterator[Engine]:
    """Create related tables across SQLite's memory and file URL forms."""
    url = (
        f"sqlite:///{tmp_path / 'service.db'}"
        if request.param == "file"
        else str(request.param)
    )
    engine = create_db_engine(url)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE parent (id INTEGER PRIMARY KEY)"))
        connection.execute(
            text(
                "CREATE TABLE child (id INTEGER PRIMARY KEY, "
                "parent_id INTEGER NOT NULL REFERENCES parent(id) "
                "ON DELETE CASCADE)",
            ),
        )
    yield engine
    engine.dispose()
