"""OpenTelemetry tracing."""

from http import HTTPStatus

from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from app.core.config import Settings
from app.core.telemetry import configure_telemetry
from app.main import create_app


def test_disabled_telemetry_traces_nothing() -> None:
    """By default no provider is built and no exporter is contacted."""
    application = FastAPI()

    assert configure_telemetry(application, Settings()) is None


def test_enabled_telemetry_traces_requests() -> None:
    """Each request becomes a span named for the app, exported in memory."""
    exporter = InMemorySpanExporter()
    application = create_app()
    provider = configure_telemetry(
        application,
        Settings(otel_enabled=True, app_name="traced"),
        exporter,
    )
    assert provider is not None

    with TestClient(application) as client:
        assert client.get("/health").status_code == HTTPStatus.OK
    provider.force_flush()
    FastAPIInstrumentor.uninstrument_app(application)

    spans = exporter.get_finished_spans()
    assert any(span.name == "GET /health" for span in spans)
    assert {span.resource.attributes["service.name"] for span in spans} == {
        "traced",
    }
