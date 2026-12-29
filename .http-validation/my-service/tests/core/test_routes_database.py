"""Readiness against a real database: it follows the database up and down."""

from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text

from app.db.engine import create_db_engine
from app.main import create_app
from tests.problems import problem

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.docker

READY = "/health/ready"
CONNECTIONS = text(
    "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity "
    "WHERE datname = :name AND pid <> pg_backend_pid()",
)


def allow_connections(postgres_url: str, name: str, *, allowed: bool) -> None:
    """Open or close the database to new connections, and drop the old ones."""
    admin = create_db_engine(postgres_url).execution_options(
        isolation_level="AUTOCOMMIT",
    )
    with admin.connect() as connection:
        connection.execute(
            text(f'ALTER DATABASE "{name}" ALLOW_CONNECTIONS {allowed}'),
        )
        if not allowed:
            connection.execute(CONNECTIONS, {"name": name})
    admin.dispose()


@pytest.fixture
def outage(
    postgres_url: str,
    migrated_database: str,
) -> Iterator[tuple[str, str]]:
    """Give what a test needs to take its database down, and bring it back."""
    name = str(make_url(migrated_database).database)
    yield postgres_url, name
    allow_connections(postgres_url, name, allowed=True)


@pytest.mark.usefixtures("migrated_database")
def test_ready_answers_ok_with_a_database() -> None:
    """The probe asks the database, and it answers."""
    with TestClient(create_app()) as client:
        response = client.get(READY)

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok"}


@pytest.mark.usefixtures("configured_database")
def test_ready_allows_concurrent_probes() -> None:
    """Overlapping probes of a reachable database all answer 200."""
    with TestClient(create_app()) as client, ThreadPoolExecutor() as probes:
        responses = [probes.submit(client.get, READY) for _ in range(10)]
        codes = [response.result().status_code for response in responses]

    assert codes == [HTTPStatus.OK for _ in range(10)]


def test_ready_follows_the_database_down_and_up(
    outage: tuple[str, str],
) -> None:
    """A database that goes away fails the probe, and its return passes it."""
    with TestClient(create_app()) as client:
        codes = [client.get(READY).status_code]
        allow_connections(*outage, allowed=False)
        down = client.get(READY)
        codes += [down.status_code, client.get("/health/live").status_code]
        allow_connections(*outage, allowed=True)
        codes.append(client.get(READY).status_code)

    assert down.json() == problem(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "The database is not reachable.",
    )
    assert codes == [
        HTTPStatus.OK,
        HTTPStatus.SERVICE_UNAVAILABLE,
        HTTPStatus.OK,
        HTTPStatus.OK,
    ]
