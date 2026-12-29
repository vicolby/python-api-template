"""A real PostgreSQL for the tests, started once with testcontainers.

The tests that use these fixtures need a running Docker daemon: each module
of them sets ``pytestmark = pytest.mark.docker``, and ``pytest -m "not docker"``
skips them. Each test gets a database of its own, dropped afterwards.
"""

import io
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url, text
from testcontainers.community.postgres import PostgresContainer

from app.db.engine import create_db_engine

if TYPE_CHECKING:
    from collections.abc import Iterator

ALEMBIC_INI: Final = Path(__file__).resolve().parents[1] / "alembic.ini"
POSTGRES_IMAGE: Final = "postgres:18"
TEMPLATE_DATABASE: Final = "template_migrated"
CREATE: Final = 'CREATE DATABASE "{name}" TEMPLATE "{template}"'
DROP: Final = 'DROP DATABASE "{name}" WITH (FORCE)'


def alembic_config_for(url: str) -> Config:
    """Configure Alembic as the CLI would, on the database of the URL.

    Its messages go to a buffer, as the process stdout may be closed.
    """
    config = Config(str(ALEMBIC_INI), stdout=io.StringIO())
    config.set_main_option("sqlalchemy.url", url)
    return config


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """Start one PostgreSQL container for the session, and give its URL."""
    with PostgresContainer(POSTGRES_IMAGE, driver="psycopg") as container:
        yield container.get_connection_url()


def create_database(
    postgres_url: str,
    name: str,
    template: str = "template1",
) -> str:
    """Create a database, maybe copied from a template, and give its URL."""
    admin = create_db_engine(postgres_url).execution_options(
        isolation_level="AUTOCOMMIT",
    )
    with admin.connect() as connection:
        connection.execute(
            text(CREATE.format(name=name, template=template)),
        )
    admin.dispose()
    url = make_url(postgres_url).set(database=name)
    return url.render_as_string(hide_password=False)


def drop_database(postgres_url: str, name: str) -> None:
    """Drop a database, closing the connections still open to it."""
    admin = create_db_engine(postgres_url).execution_options(
        isolation_level="AUTOCOMMIT",
    )
    with admin.connect() as connection:
        connection.execute(text(DROP.format(name=name)))
    admin.dispose()


@pytest.fixture(scope="session")
def migrated_template(postgres_url: str) -> str:
    """Migrate one database to the head, for the tests to copy."""
    url = create_database(postgres_url, TEMPLATE_DATABASE)
    command.upgrade(alembic_config_for(url), "head")
    return TEMPLATE_DATABASE


@pytest.fixture
def database_url(postgres_url: str) -> Iterator[str]:
    """Give each test the URL of a new, empty database, dropped afterwards."""
    unique = uuid.uuid4().hex
    name = f"test_{unique}"
    yield create_database(postgres_url, name)
    drop_database(postgres_url, name)


@pytest.fixture
def migrated_database_url(
    postgres_url: str,
    migrated_template: str,
) -> Iterator[str]:
    """Give each test the URL of its own copy of the migrated database."""
    unique = uuid.uuid4().hex
    name = f"test_{unique}"
    yield create_database(postgres_url, name, migrated_template)
    drop_database(postgres_url, name)
