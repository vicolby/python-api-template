"""The app of the probes, measured in memory, for the metrics tests."""

from typing import Any

from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import (
    ExponentialHistogramDataPoint,
    HistogramDataPoint,
    InMemoryMetricReader,
    NumberDataPoint,
)

from app.core.config import Settings
from app.core.metrics import REQUESTS, configure_metrics
from tests.core.probes import build_app

type Point = (
    NumberDataPoint | HistogramDataPoint | ExponentialHistogramDataPoint
)
type Counts = dict[tuple[str, str | None, int], float]


def labels_of(point: Point) -> dict[str, Any]:
    """Give the labels of a data point of a metric."""
    return dict(point.attributes or {})


class Measured:
    """The app of the probes with its metrics read from memory."""

    def __init__(self) -> None:
        """Build the app, and the reader its metrics are read from."""
        self.reader = InMemoryMetricReader()
        application = build_app()
        provider = configure_metrics(
            application,
            Settings(otel_enabled=True, app_name="measured"),
            self.reader,
        )
        assert isinstance(provider, MeterProvider)
        self.provider = provider
        self.client = TestClient(application, raise_server_exceptions=False)

    def points(self, name: str) -> list[Point]:
        """Read the data points of the metric, as exported now."""
        exported = self.reader.get_metrics_data()
        if exported is None:
            return []
        scope = exported.resource_metrics[0].scope_metrics[0]
        return [
            point
            for metric in scope.metrics
            if metric.name == name
            for point in metric.data.data_points
        ]

    def counts(self) -> Counts:
        """Count the requests by method, route and status."""
        counted: Counts = {}
        for point in self.points(REQUESTS):
            assert isinstance(point, NumberDataPoint)
            labels = labels_of(point)
            counted[
                (
                    labels["http.request.method"],
                    labels.get("http.route"),
                    labels["http.response.status_code"],
                )
            ] = point.value
        return counted
