"""OpenTelemetry tracing of requests that crash."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Final

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from tests.core.browser import ALLOW_ORIGIN, APP, ORIGIN, ORIGINS
from tests.core.probes import REQUEST_ID_HEADER
from tests.core.traces import traced_client

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.logs import JsonLogs

CRASHES: Final = pytest.mark.parametrize(
    ("path", "status"),
    [("/boom", HTTPStatus.INTERNAL_SERVER_ERROR), ("/stream", HTTPStatus.OK)],
)
DEBUG: Final = pytest.mark.parametrize("debug", ["false", "true"])


@CRASHES
@DEBUG
def test_crashes_are_recorded_on_the_server_span(
    configure: Callable[[str, str], None],
    json_logs: JsonLogs,
    path: str,
    status: HTTPStatus,
    debug: str,
) -> None:
    """Crashes before and after response start retain tracing diagnostics."""
    configure("DEBUG", debug)
    exporter = InMemorySpanExporter()

    with traced_client(exporter) as client:
        response = client.get(
            path,
            headers={REQUEST_ID_HEADER: "req-traced-crash"},
        )

    assert response.status_code == status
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


@CRASHES
@DEBUG
def test_traced_crashes_carry_the_http_policies(
    configure: Callable[[str, str], None],
    path: str,
    status: HTTPStatus,
    debug: str,
) -> None:
    """A crash under tracing still answers with CORS and security headers."""
    configure(ORIGINS, APP)
    configure("DEBUG", debug)

    with traced_client(InMemorySpanExporter()) as client:
        response = client.get(path, headers={ORIGIN: APP})

    assert response.status_code == status
    assert response.headers[ALLOW_ORIGIN] == APP
    assert response.headers["x-content-type-options"] == "nosniff"
