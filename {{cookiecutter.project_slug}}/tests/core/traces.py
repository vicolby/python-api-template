"""Tracing requests of the probe app, for the logging and crash tests."""

import contextlib
from typing import TYPE_CHECKING

from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from app.core.config import Settings
from app.core.telemetry import configure_telemetry
from tests.core.probes import build_app

if TYPE_CHECKING:
    from collections.abc import Iterator


def traced_request(path: str) -> str:
    """Make a traced request, and return the trace id of its server span."""
    exporter = InMemorySpanExporter()
    application = build_app()
    provider = configure_telemetry(
        application,
        Settings(otel_enabled=True),
        exporter,
    )
    assert provider is not None

    with TestClient(application) as client:
        client.get(path)
    provider.force_flush()
    FastAPIInstrumentor.uninstrument_app(application)

    # The server span ends last: the spans of its ASGI events ended before.
    context = exporter.get_finished_spans()[-1].context
    return trace.format_trace_id(context.trace_id)


@contextlib.contextmanager
def traced_client(exporter: InMemorySpanExporter) -> Iterator[TestClient]:
    """Serve the app traced to the exporter, then flush and stop the tracing.

    Failures are answered, not raised, as a server answers them.
    """
    application = build_app()
    provider = configure_telemetry(
        application,
        Settings(otel_enabled=True),
        exporter,
    )
    assert provider is not None
    with TestClient(application, raise_server_exceptions=False) as client:
        yield client
    provider.force_flush()
    FastAPIInstrumentor.uninstrument_app(application)
    provider.shutdown()
