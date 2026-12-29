"""The ASGI application: ``uvicorn app.main:app``."""

import contextlib
from typing import TYPE_CHECKING

from fastapi import FastAPI

from app.core import hardening, metrics, telemetry
from app.core.config import get_settings
from app.core.exception_handlers import EXCEPTION_HANDLERS
from app.core.logs import configure_logging, drain_logging
from app.core.middleware import RequestContextMiddleware
from app.db import engine, probe
from app.routes import api_router
from app.services.rates import close_exchange_rates

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

METRICS_SHUTDOWN_TIMEOUT = 5000


@contextlib.asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Serve requests, then close the connections the service opened.

    The logs are drained last, so that nothing logged while stopping is lost.
    """
    async with contextlib.AsyncExitStack() as shutdown:
        shutdown.callback(drain_logging, get_settings())
        if application.state.metrics_provider is not None:
            shutdown.callback(
                application.state.metrics_provider.shutdown,
                timeout_millis=METRICS_SHUTDOWN_TIMEOUT,
            )
        shutdown.push_async_callback(engine.dispose_engine)
        shutdown.push_async_callback(close_exchange_rates)
        database_probe = probe.DatabaseProbe()
        application.state.database_probe = database_probe
        shutdown.push_async_callback(database_probe.close)
        yield


def create_app() -> FastAPI:
    """Build the application from the settings, with logs, metrics, traces.

    The request context is added after the hardening, so that it wraps it:
    a 413 or a refused preflight still carries the request id and is in the
    access log. Telemetry comes last, so that its span is open around the
    middleware.
    """
    settings = get_settings()
    configure_logging(settings)
    application = FastAPI(
        title=settings.app_name,
        debug=settings.debug,
        lifespan=lifespan,
        exception_handlers=dict(EXCEPTION_HANDLERS),
    )
    application.include_router(api_router)
    hardening.configure_hardening(application, settings)
    application.add_middleware(RequestContextMiddleware)
    application.state.metrics_provider = metrics.configure_metrics(
        application,
        settings,
    )
    telemetry.configure_telemetry(application, settings)
    return application


app = create_app()
