"""The lifespan of the app against a real database."""

import time
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text

from app.db.engine import create_db_engine
from app.main import create_app

if TYPE_CHECKING:
    from sqlalchemy import Engine

pytestmark = pytest.mark.docker

CLOSE_DEADLINE = 5
POLL_INTERVAL = 0.05

CONNECTIONS = text(
    "SELECT count(*) FROM pg_stat_activity WHERE datname = :name",
)


def count_connections(admin: Engine, name: str | None) -> int:
    """Count the connections open to the database."""
    with admin.connect() as connection:
        return int(connection.scalar(CONNECTIONS, {"name": name}) or 0)


def connections_left(admin: Engine, name: str | None) -> int:
    """Count the connections until none is left, or the deadline passes.

    A closed connection stays listed until its server process has exited.
    """
    deadline = time.monotonic() + CLOSE_DEADLINE
    left = count_connections(admin, name)
    while left and time.monotonic() < deadline:
        time.sleep(POLL_INTERVAL)
        left = count_connections(admin, name)
    return left


def test_shutdown_closes_every_connection(
    postgres_url: str,
    migrated_database: str,
) -> None:
    """The pool keeps a connection while serving, and none after shutdown."""
    name = make_url(migrated_database).database
    admin = create_db_engine(postgres_url)

    with TestClient(create_app()) as client:
        client.get("/health/ready")
        serving = count_connections(admin, name)
    stopped = connections_left(admin, name)
    admin.dispose()

    assert (serving, stopped) == (1, 0)
