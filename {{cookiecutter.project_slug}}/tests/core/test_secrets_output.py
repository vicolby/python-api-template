"""Secret settings stay out of logs, problems and spans."""

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from app.db.engine import get_engine, get_session_factory
from app.main import create_app
from tests.core.secrets import DB_LOGIN, HEADERS, KEY, leaked
from tests.core.traces import traced_client
from tests.logs import flush_logs
from tests.ports import free_port

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

READY = "/health/ready"


@pytest.fixture
def secret_environment(
    configure: Callable[[str, str], None],
) -> Iterator[None]:
    """Set every secret in the environment, with a database that is down."""
    url = f"postgresql+psycopg://app:{DB_LOGIN}@127.0.0.1:{free_port()}/db"
    configure("DATABASE_URL", url)
    configure("RATES_API_KEY", KEY)
    configure("OTEL_HEADERS", HEADERS)
    yield
    for cache in (get_engine, get_session_factory):
        cache.cache_clear()


@pytest.mark.usefixtures("secret_environment")
def test_startup_and_requests_log_no_secret(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Starting the app and serving requests writes no secret to stderr."""
    with TestClient(create_app()) as client:
        client.get("/health/live")
        client.get(READY)
    flush_logs()

    assert leaked(capsys.readouterr().err) == []


@pytest.mark.usefixtures("secret_environment")
def test_a_failing_database_tells_no_secret(
    client: TestClient,
    log_messages: list[str],
) -> None:
    """The problem, and the log of the failure, show no password."""
    response = client.get(READY)

    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert leaked(response.text) == []
    assert leaked(response.headers) == []
    assert leaked(log_messages) == []


@pytest.mark.usefixtures("secret_environment")
def test_spans_carry_no_secret() -> None:
    """The attributes of a span and of its resource show no secret."""
    exporter = InMemorySpanExporter()
    with traced_client(exporter) as client:
        client.get(READY)

    spans = exporter.get_finished_spans()
    assert spans
    assert leaked([span.to_json() for span in spans]) == []
