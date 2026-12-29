"""OpenTelemetry tracing."""

import re
from http import HTTPStatus
from typing import TYPE_CHECKING

from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from app.core.config import Settings
from app.core.telemetry import configure_telemetry
from app.main import create_app
from tests.core.traces import traced_request

if TYPE_CHECKING:
    from tests.logs import JsonLogs


SPAN_ID = re.compile(r"[0-9a-f]{16}")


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
        assert client.get("/health/live").status_code == HTTPStatus.OK
    provider.force_flush()
    FastAPIInstrumentor.uninstrument_app(application)

    spans = exporter.get_finished_spans()
    assert any(span.name == "GET /health/live" for span in spans)
    assert {span.resource.attributes["service.name"] for span in spans} == {
        "traced",
    }


def test_traced_records_have_the_trace_id(
    json_logs: JsonLogs,
) -> None:
    """The route's records and the access record name the request's trace."""
    trace_id = traced_request("/things/1")

    traces = {
        entry["message"]: entry["trace_id"]
        for entry in json_logs()
        if "trace_id" in entry
    }

    assert traces["reading a thing"] == trace_id
    assert traces["GET /things/{thing_id} 200"] == trace_id


def test_a_traced_record_has_a_span_id(json_logs: JsonLogs) -> None:
    """Besides the trace id, the record has the id of the span."""
    traced_request("/things/1")

    entries = [entry for entry in json_logs() if "span_id" in entry]

    assert entries
    assert all(SPAN_ID.fullmatch(entry["span_id"]) for entry in entries)


def test_untraced_records_have_no_trace_ids(
    json_logs: JsonLogs,
) -> None:
    """With telemetry off there is no span, so no ids are made up."""
    with TestClient(create_app()) as client:
        client.get("/health/live")

    entries = json_logs()

    assert entries
    assert all("trace_id" not in entry for entry in entries)
