"""Fixtures for the database tests."""

import io
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from alembic.config import Config
from sqlalchemy import text

from app.core.config import get_settings
from app.db.engine import create_db_engine, get_engine, get_session_factory

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy import Engine

URL_VARIABLE = "{{ cookiecutter.__env_prefix }}DATABASE_URL"
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    """Give each test the URL of its own SQLite file database."""
    database = tmp_path / "service.db"
    return f"sqlite:///{database}"


@pytest.fixture
def configured_database(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
) -> Iterator[str]:
    """Point the settings at the test's own database and give its URL."""
    monkeypatch.setenv(URL_VARIABLE, database_url)
    caches = (get_settings, get_engine, get_session_factory)
    for cache in caches:
        cache.cache_clear()
    yield database_url
    for cache in caches:
        cache.cache_clear()


@pytest.fixture
def sqlite_engine(database_url: str) -> Iterator[Engine]:
    """Create related tables in the test's own SQLite database."""
    engine = create_db_engine(database_url)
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


@pytest.fixture
def alembic_config(database_url: str) -> Config:
    """Configure Alembic as the CLI would, on the test's own database.

    Its messages go to a buffer, as the process stdout may be closed.
    """
    config = Config(str(ALEMBIC_INI), stdout=io.StringIO())
    config.set_main_option("sqlalchemy.url", database_url)
    return config
