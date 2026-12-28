"""Readiness against a real database: it follows the database up and down."""

import time
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from testcontainers.community.postgres import PostgresContainer

from app.core.config import get_settings
from app.db.engine import create_db_engine
from app.main import create_app
from tests.conftest import URL_VARIABLE
from tests.postgres import POSTGRES_IMAGE
from tests.problems import problem

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.docker

READY = "/health/ready"
CONNECTIONS = text(
    "SELECT pg_terminate_backend(pid, 5000) FROM pg_stat_activity "
    "WHERE datname = :name AND pid <> pg_backend_pid()",
)
READY_TIMEOUT = 0.3
PROBE_DEADLINE = 1
RECOVERY_DEADLINE = 5
POLL_INTERVAL = 0.05


def wait_until_ready(client: TestClient) -> None:
    """Allow cold connection setup or recovery before testing an outage."""
    deadline = time.monotonic() + RECOVERY_DEADLINE
    response = client.get(READY)
    while (
        response.status_code != HTTPStatus.OK
        and time.monotonic() < deadline
    ):
        time.sleep(POLL_INTERVAL)
        response = client.get(READY)

    assert response.status_code == HTTPStatus.OK


@pytest.fixture
def pausable_database(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[PostgresContainer]:
    """Give the test its own database, so pausing cannot affect other tests."""
    with PostgresContainer(POSTGRES_IMAGE, driver="psycopg") as database:
        monkeypatch.setenv(URL_VARIABLE, database.get_connection_url())
        monkeypatch.setenv(
            "{{ cookiecutter.__env_prefix }}READY_TIMEOUT",
            str(READY_TIMEOUT),
        )
        get_settings.cache_clear()
        try:
            yield database
        finally:
            get_settings.cache_clear()


def test_ready_is_bounded_when_a_pooled_connection_hangs(
    pausable_database: PostgresContainer,
) -> None:
    """READY_TIMEOUT bounds HTTP even when an established connection hangs.

    The documented timeout is the oracle. Waiting for psycopg's cancellation
    would instead delay the first 503 by about ten seconds.
    """
    database = pausable_database.get_wrapped_container()
    with TestClient(create_app()) as client:
        wait_until_ready(client)
        database.pause()
        try:
            for _ in range(3):
                started = time.monotonic()
                response = client.get(READY)
                waited = time.monotonic() - started

                assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
                assert waited < PROBE_DEADLINE
            assert client.get("/health/live").status_code == HTTPStatus.OK
        finally:
            database.unpause()

        wait_until_ready(client)


def test_shutdown_finishes_a_hung_readiness_probe(
    pausable_database: PostgresContainer,
) -> None:
    """A timed-out probe cannot hold up shutdown while its database hangs."""
    database = pausable_database.get_wrapped_container()
    try:
        with TestClient(create_app()) as client:
            wait_until_ready(client)
            database.pause()
            response = client.get(READY)
            assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            started = time.monotonic()
        waited = time.monotonic() - started
    finally:
        database.unpause()

    assert waited < PROBE_DEADLINE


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

    assert codes == [HTTPStatus.OK] * 10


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
