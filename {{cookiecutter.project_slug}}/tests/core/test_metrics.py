"""OpenTelemetry request metrics."""

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from fastapi import FastAPI
from opentelemetry.sdk.metrics.export import HistogramDataPoint

from app.core.config import Settings
from app.core.metrics import DURATION, configure_metrics
from tests.core.measured import Measured

if TYPE_CHECKING:
    from collections.abc import Iterator

REQUESTS_MADE = 2
SLOW = 5
EXPECTED_DURATION_BUCKETS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.075,
    0.1,
    0.25,
    0.5,
    0.75,
    1.0,
    2.5,
    5.0,
    7.5,
    10.0,
)


@pytest.fixture
def measured() -> Iterator[Measured]:
    """Serve the measured app, and stop its provider afterwards."""
    app = Measured()
    with app.client:
        yield app
    app.provider.shutdown()


def test_disabled_telemetry_measures_nothing() -> None:
    """By default no provider is built and no exporter is contacted."""
    application = FastAPI()

    assert configure_metrics(application, Settings()) is None
    assert not application.user_middleware


def test_durations_are_a_histogram_in_seconds(measured: Measured) -> None:
    """Export the seconds and boundaries in OTel's HTTP metrics convention."""
    for _ in range(REQUESTS_MADE):
        measured.client.get("/things/1")

    point = measured.points(DURATION)[0]

    assert isinstance(point, HistogramDataPoint)
    assert point.count == REQUESTS_MADE
    assert 0 <= point.sum < SLOW
    assert tuple(point.explicit_bounds) == EXPECTED_DURATION_BUCKETS
    assert sum(point.bucket_counts) == REQUESTS_MADE


def test_the_service_is_named(measured: Measured) -> None:
    """The metrics carry the name of the service, as the spans do."""
    measured.client.get("/health/live")

    exported = measured.reader.get_metrics_data()

    assert exported is not None
    assert {
        resource.resource.attributes["service.name"]
        for resource in exported.resource_metrics
    } == {"measured"}


def test_the_provider_is_not_global(measured: Measured) -> None:
    """Another app's metrics are never recorded into this one's."""
    other = Measured()
    with other.client:
        assert other.client.get("/things/1").status_code == HTTPStatus.OK

    assert not measured.counts()
    assert sum(other.counts().values()) == 1
    other.provider.shutdown()
