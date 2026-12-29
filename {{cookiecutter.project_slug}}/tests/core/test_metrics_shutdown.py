"""Pending request metrics are exported during application shutdown."""

import io
import json
from http import HTTPStatus
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics.export import ConsoleMetricExporter

from app import main
from app.core import metrics, telemetry
from app.core.config import Settings


@pytest.fixture
def exported(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    """Capture real SDK exports while isolating the telemetry transports."""
    output = io.StringIO()
    monkeypatch.setattr(
        main,
        "get_settings",
        Mock(return_value=Settings(otel_enabled=True)),
    )
    monkeypatch.setattr(
        metrics,
        "OTLPMetricExporter",
        Mock(return_value=ConsoleMetricExporter(out=output)),
    )
    monkeypatch.setattr(telemetry, "configure_telemetry", Mock())
    return output


def test_lifespan_exports_pending_requests(exported: io.StringIO) -> None:
    """A completed request must be exported before lifespan returns."""
    application = main.create_app()
    with TestClient(application) as client:
        assert client.get("/health/live").status_code == HTTPStatus.OK
        assert application.state.metrics_provider is not None
        assert not exported.getvalue()

    resource = json.loads(exported.getvalue())["resource_metrics"][0]
    measurements = resource["scope_metrics"][0]["metrics"]
    requests = next(
        metric
        for metric in measurements
        if metric["name"] == "http.server.requests"
    )
    assert requests["data"]["data_points"][0]["value"] == 1
