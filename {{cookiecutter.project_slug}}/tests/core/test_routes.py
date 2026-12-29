"""The service-wide routes: liveness, and readiness without a database."""

import socket
import time
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.schemas import HealthRead
from app.main import create_app
from tests.problems import PROBLEM, problem

if TYPE_CHECKING:
    from collections.abc import Iterator

READY = "/health/ready"
READY_TIMEOUT_VARIABLE = "{{ cookiecutter.__env_prefix }}READY_TIMEOUT"
NOT_REACHABLE = problem(
    HTTPStatus.SERVICE_UNAVAILABLE,
    "The database is not reachable.",
)


@pytest.fixture
def silent_database(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[str]:
    """Give a PostgreSQL that accepts connections and never answers."""
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        url = f"postgresql+psycopg://postgres:postgres@127.0.0.1:{port}/db"
        monkeypatch.setenv("{{ cookiecutter.__env_prefix }}DATABASE_URL", url)
        monkeypatch.setenv(READY_TIMEOUT_VARIABLE, "0.3")
        get_settings.cache_clear()
        yield url
    get_settings.cache_clear()


def test_live_answers_ok(client: TestClient) -> None:
    """The liveness probe answers 200 with status ok."""
    response = client.get("/health/live")

    assert response.status_code == HTTPStatus.OK
    assert HealthRead.model_validate_json(response.content).status == "ok"


@pytest.mark.usefixtures("unreachable_database")
def test_live_does_not_ask_the_database(client: TestClient) -> None:
    """A database that is down does not make the process look dead."""
    assert client.get("/health/live").status_code == HTTPStatus.OK


@pytest.mark.usefixtures("unreachable_database")
def test_ready_fails_while_the_database_is_down(client: TestClient) -> None:
    """Connection refused answers 503 as a problem, with nothing private."""
    response = client.get(READY)

    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == NOT_REACHABLE


@pytest.mark.usefixtures("silent_database")
def test_ready_fails_when_the_database_hangs() -> None:
    """A database that hangs fails the probe after the timeout, not never."""
    with TestClient(create_app()) as client:
        started = time.perf_counter()
        response = client.get(READY)
        waited = time.perf_counter() - started

    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json() == NOT_REACHABLE
    assert waited < get_settings().database_connect_timeout


@pytest.mark.usefixtures("unreachable_database")
def test_a_failing_probe_is_logged_by_type(
    client: TestClient,
    log_messages: list[str],
) -> None:
    """The log says what failed, by type, and the address stays out of it."""
    client.get(READY)

    assert "UnavailableError answered a problem\n" in log_messages
    assert not any("127.0.0.1" in message for message in log_messages)


def test_a_documented_failure_is_a_problem(client: TestClient) -> None:
    """The OpenAPI document names the problem and its media type."""
    document = client.get("/openapi.json").json()
    responses = document["paths"][READY]["get"]["responses"]
    unavailable = responses[str(HTTPStatus.SERVICE_UNAVAILABLE.value)]

    assert unavailable["content"][PROBLEM] == {
        "schema": {"$ref": "#/components/schemas/Problem"},
    }
    schemas = document["components"]["schemas"]
    assert "detail" in schemas["Problem"]["properties"]
    assert "HTTPValidationError" not in schemas
