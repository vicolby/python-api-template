"""Readiness and shutdown stay bounded when PostgreSQL hangs."""

import contextlib
import time
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from testcontainers.community.postgres import PostgresContainer

from app.core.config import get_settings
from app.main import create_app
from tests.conftest import URL_VARIABLE
from tests.postgres import POSTGRES_IMAGE

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.docker

READY = "/health/ready"
READY_TIMEOUT = 0.3
PROBE_DEADLINE = 1
RECOVERY_DEADLINE = 5
POLL_INTERVAL = 0.05


def wait_until_ready(client: TestClient) -> None:
    """Allow cold connection setup or recovery before testing an outage."""
    deadline = time.monotonic() + RECOVERY_DEADLINE
    response = client.get(READY)
    while response.status_code != HTTPStatus.OK and time.monotonic() < deadline:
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


def test_ready_is_bounded_on_a_hung_connection(
    pausable_database: PostgresContainer,
) -> None:
    """READY_TIMEOUT bounds HTTP even when an established connection hangs.

    The documented timeout is the oracle. Waiting for psycopg's cancellation
    would instead delay the first 503 by about ten seconds.
    """
    database = pausable_database.get_wrapped_container()
    with TestClient(create_app()) as client:
        wait_until_ready(client)
        with contextlib.ExitStack() as cleanup:
            database.pause()
            cleanup.callback(database.unpause)
            for _ in range(3):
                started = time.monotonic()
                response = client.get(READY)
                assert time.monotonic() - started < PROBE_DEADLINE
                assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            assert client.get("/health/live").status_code == HTTPStatus.OK

        wait_until_ready(client)


def test_shutdown_finishes_a_hung_readiness_probe(
    pausable_database: PostgresContainer,
) -> None:
    """A timed-out probe cannot hold up shutdown while its database hangs."""
    database = pausable_database.get_wrapped_container()
    with contextlib.ExitStack() as cleanup:
        with TestClient(create_app()) as client:
            wait_until_ready(client)
            database.pause()
            cleanup.callback(database.unpause)
            response = client.get(READY)
            assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            started = time.monotonic()
        assert time.monotonic() - started < PROBE_DEADLINE
