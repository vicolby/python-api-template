"""Request metrics with OpenTelemetry, exported over OTLP when enabled.

Every request is counted and timed with the labels of its method, route and
status. The route is the template of the path, such as
``/v1/orders/{order_id}``, so that the number of series never grows with the
ids callers send; a path that matches no route has no route label. The rate
of requests is the count, the errors are the requests answered with a status
of 500 or more, and the duration is a histogram in seconds.
"""

import dataclasses
import time
from http import HTTPMethod, HTTPStatus
from typing import TYPE_CHECKING, Any, Final

from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
    OTLPMetricExporter,
)
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import (
    MetricReader,
    PeriodicExportingMetricReader,
)

from app.core.telemetry import (
    otlp_headers,
    route_template,
    service_resource,
)

if TYPE_CHECKING:
    from fastapi import FastAPI
    from opentelemetry.metrics import Counter, Histogram
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

    from app.core.config import Settings

REQUESTS: Final = "http.server.requests"
DURATION: Final = "http.server.request.duration"
# The boundaries OpenTelemetry advises for the duration of a request, in
# seconds: its defaults are meant for milliseconds.
DURATION_BUCKETS: Final = (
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
KNOWN_METHODS: Final = frozenset(method.value for method in HTTPMethod)
# What a method that is not a standard one is called, since a caller may send
# any word.
OTHER_METHOD: Final = "_OTHER"


@dataclasses.dataclass(slots=True)
class Answer:
    """The status a request was answered with, once it is known."""

    send: Send
    status: int | None = None

    async def respond(self, message: Message) -> None:
        """Send a message of the response, noting the status of its head."""
        if message["type"] == "http.response.start":
            self.status = message["status"]
        await self.send(message)


def labels_of(scope: Scope, status: int) -> dict[str, Any]:
    """Name the request by its method, its route template and its status."""
    method = scope["method"]
    labels: dict[str, Any] = {
        "http.request.method": (
            method if method in KNOWN_METHODS else OTHER_METHOD
        ),
        "http.response.status_code": status,
    }
    route = route_template(scope)
    if route is not None:
        labels["http.route"] = route
    return labels


class MetricsMiddleware:
    """Count each HTTP request and time it, as the request ends."""

    def __init__(
        self,
        app: ASGIApp,
        requests: Counter,
        duration: Histogram,
    ) -> None:
        """Wrap the application, to record into the instruments."""
        self.app = app
        self.requests = requests
        self.duration = duration

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Serve an HTTP request, then record how it went.

        A crash before the response starts is recorded as a 500, and one
        after it keeps the status already sent. Both propagate.
        """
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        answer = Answer(send)
        started = time.perf_counter()
        try:
            await self.app(scope, receive, answer.respond)
        except Exception:
            if answer.status is None:
                answer.status = HTTPStatus.INTERNAL_SERVER_ERROR
            raise
        finally:
            self.record(scope, answer, time.perf_counter() - started)

    def record(self, scope: Scope, answer: Answer, seconds: float) -> None:
        """Record a request that was answered, or failed."""
        if answer.status is None:
            return
        labels = labels_of(scope, answer.status)
        self.requests.add(1, labels)
        self.duration.record(seconds, labels)


def configure_metrics(
    application: FastAPI,
    settings: Settings,
    reader: MetricReader | None = None,
) -> MeterProvider | None:
    """Measure the requests of the application, when telemetry is enabled.

    As with traces, the provider belongs to the application and is never made
    global. The metrics go to ``reader``, which defaults to a periodic
    exporter of the OTLP endpoint in the settings. The caller must retain
    and shut down the returned provider, as ``app.main.lifespan`` does.
    """
    if not settings.otel_enabled:
        return None
    provider = MeterProvider(
        resource=service_resource(settings),
        metric_readers=[
            reader
            or PeriodicExportingMetricReader(
                OTLPMetricExporter(
                    endpoint=settings.otel_metrics_endpoint,
                    headers=otlp_headers(settings),
                ),
            ),
        ],
    )
    meter = provider.get_meter(__name__)
    application.add_middleware(
        MetricsMiddleware,
        requests=meter.create_counter(
            REQUESTS,
            unit="{request}",
            description="Requests answered, by method, route and status.",
        ),
        duration=meter.create_histogram(
            DURATION,
            unit="s",
            description="Seconds to answer a request.",
            explicit_bucket_boundaries_advisory=DURATION_BUCKETS,
        ),
    )
    return provider
