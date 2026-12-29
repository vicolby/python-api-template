"""Tracing with OpenTelemetry, exported over OTLP when enabled."""

from typing import TYPE_CHECKING, Final

from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
    OTLPSpanExporter,
)
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

if TYPE_CHECKING:
    from fastapi import FastAPI
    from opentelemetry.sdk.trace.export import SpanExporter
    from starlette.types import Scope

    from app.core.config import Settings

FASTAPI_KEY: Final = "fastapi"
CONTEXT_KEY: Final = "effective_route_context"


def service_resource(settings: Settings) -> Resource:
    """Name the service, as every span and metric it exports says."""
    return Resource.create({SERVICE_NAME: settings.app_name})


def route_template(scope: Scope) -> str | None:
    """Name the route that matched a request, by its whole path template.

    ``scope["route"].path`` is the path the route was declared with: a router
    included under a prefix, such as ``/v1``, does not add it there. FastAPI
    puts the whole template, ``/v1/orders/{order_id}``, in the effective route
    context of the request. Logs and metrics name a request by it, so that a
    version, like an id, never makes two routes of one. ``None`` means that no
    route matched.
    """
    context = scope.get(FASTAPI_KEY, {}).get(CONTEXT_KEY)
    path = getattr(context, "path", None)
    if path is None:
        path = getattr(scope.get("route"), "path", None)
    return path if isinstance(path, str) else None


def configure_telemetry(
    application: FastAPI,
    settings: Settings,
    exporter: SpanExporter | None = None,
) -> TracerProvider | None:
    """Trace the requests of the application, when telemetry is enabled.

    The provider belongs to the application and is never made global, so
    that each application traces on its own. Spans go to ``exporter``, which
    defaults to the OTLP endpoint in the settings.
    """
    if not settings.otel_enabled:
        return None
    provider = TracerProvider(resource=service_resource(settings))
    provider.add_span_processor(
        BatchSpanProcessor(
            exporter or OTLPSpanExporter(endpoint=settings.otel_endpoint),
        ),
    )
    FastAPIInstrumentor.instrument_app(application, tracer_provider=provider)
    return provider
