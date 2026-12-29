"""The ASGI application: ``uvicorn app.main:app``."""

import contextlib
from typing import TYPE_CHECKING, override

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

    from starlette.types import Receive, Scope, Send

    from app.core.config import Settings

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


class Application(FastAPI):
    """Keep HTTP policies outside the framework's error renderer."""

    def __init__(self, settings: Settings) -> None:
        """Build the framework and wrap its complete ASGI entry point."""
        super().__init__(
            title=settings.app_name,
            debug=settings.debug,
            lifespan=lifespan,
            exception_handlers=dict(EXCEPTION_HANDLERS),
        )
        self.http_app = hardening.configure_hardening(
            self,
            settings,
            super().__call__,
        )

    @override
    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Serve HTTP policies around normal and framework error responses."""
        await self.http_app(scope, receive, send)


def create_app() -> FastAPI:
    """Build the application from the settings, with logs, metrics, traces."""
    settings = get_settings()
    configure_logging(settings)
    application = Application(settings)
    application.include_router(api_router)
    application.add_middleware(RequestContextMiddleware)
    application.state.metrics_provider = metrics.configure_metrics(
        application,
        settings,
    )
    telemetry.configure_telemetry(application, settings)
    return application


app = create_app()
