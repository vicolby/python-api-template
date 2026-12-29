"""OpenTelemetry tracing of requests that crash."""

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from app.core.config import Settings, get_settings
from app.core.telemetry import configure_telemetry
from tests.core.browser import ALLOW_ORIGIN, APP, ORIGIN
from tests.core.probes import REQUEST_ID_HEADER, build_app

if TYPE_CHECKING:
    from tests.logs import JsonLogs


@pytest.mark.parametrize(
    ("path", "status"),
    [("/boom", HTTPStatus.INTERNAL_SERVER_ERROR), ("/stream", HTTPStatus.OK)],
)
@pytest.mark.parametrize("debug", [False, True])
def test_crashes_are_recorded_on_the_server_span(
    path: str,
    status: HTTPStatus,
    monkeypatch: pytest.MonkeyPatch,
    json_logs: JsonLogs,
    *,
    debug: bool,
) -> None:
    """Crashes before and after response start retain tracing diagnostics."""
    monkeypatch.setenv("{{ cookiecutter.__env_prefix }}DEBUG", str(debug))
    monkeypatch.setenv("{{ cookiecutter.__env_prefix }}CORS_ALLOWED_ORIGINS", APP)
    get_settings.cache_clear()
    exporter = InMemorySpanExporter()
    application = build_app()
    provider = configure_telemetry(
        application,
        Settings(otel_enabled=True),
        exporter,
    )
    assert provider is not None

    with TestClient(application, raise_server_exceptions=False) as client:
        response = client.get(
            path,
            headers={REQUEST_ID_HEADER: "req-traced-crash", ORIGIN: APP},
        )
        assert response.status_code == status
        assert response.headers[ALLOW_ORIGIN] == APP
        assert response.headers["x-content-type-options"] == "nosniff"
    provider.force_flush()
    FastAPIInstrumentor.uninstrument_app(application)
    provider.shutdown()

    span = next(
        span
        for span in exporter.get_finished_spans()
        if span.kind == trace.SpanKind.SERVER
    )
    assert (span.status.status_code, span.status.description) == (
        trace.StatusCode.ERROR,
        "RuntimeError: kaboom",
    )
    assert ("exception", "RuntimeError", "kaboom") in [
        (
            event.name,
            (event.attributes or {}).get("exception.type"),
            (event.attributes or {}).get("exception.message"),
        )
        for event in span.events
    ]
    assert [
        entry["request_id"]
        for entry in json_logs()
        if entry["message"] == "Unhandled exception"
    ] == ["req-traced-crash"]
