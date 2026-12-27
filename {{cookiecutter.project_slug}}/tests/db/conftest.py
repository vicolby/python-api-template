"""Fixtures for the database tests, which need a running Docker daemon."""

import io
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from alembic.config import Config
from sqlalchemy import make_url, text
from testcontainers.community.postgres import PostgresContainer

from app.core.config import get_settings
from app.db.engine import create_db_engine, get_engine, get_session_factory

if TYPE_CHECKING:
    from collections.abc import Iterator

URL_VARIABLE = "{{ cookiecutter.__env_prefix }}DATABASE_URL"
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
POSTGRES_IMAGE = "postgres:18"


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """Start one PostgreSQL container for the session, and give its URL."""
    with PostgresContainer(POSTGRES_IMAGE, driver="psycopg") as container:
        yield container.get_connection_url()


@pytest.fixture
def database_url(postgres_url: str) -> Iterator[str]:
    """Give each test the URL of a new, empty database, dropped afterwards."""
    suffix = uuid.uuid4().hex
    name = f"test_{suffix}"
    admin = create_db_engine(postgres_url).execution_options(
        isolation_level="AUTOCOMMIT",
    )
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    url = make_url(postgres_url).set(database=name)
    yield url.render_as_string(hide_password=False)
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()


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
    get_engine().dispose()
    for cache in caches:
        cache.cache_clear()


@pytest.fixture
def alembic_config(database_url: str) -> Config:
    """Configure Alembic as the CLI would, on the test's own database.

    Its messages go to a buffer, as the process stdout may be closed.
    """
    config = Config(str(ALEMBIC_INI), stdout=io.StringIO())
    config.set_main_option("sqlalchemy.url", database_url)
    return config
