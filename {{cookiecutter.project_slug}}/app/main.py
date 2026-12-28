"""The ASGI application: ``uvicorn app.main:app``."""

import contextlib
from typing import TYPE_CHECKING

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.logs import configure_logging
from app.core.telemetry import configure_telemetry
from app.db.engine import dispose_engine
from app.routes import api_router
from app.services.rates import close_exchange_rates

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Serve requests, then close the connections the service opened."""
    try:
        yield
    finally:
        await close_exchange_rates()
        await dispose_engine()


def create_app() -> FastAPI:
    """Build the application from the settings, with logs and traces."""
    settings = get_settings()
    configure_logging(settings)
    application = FastAPI(
        title=settings.app_name,
        debug=settings.debug,
        lifespan=lifespan,
    )
    application.include_router(api_router)
    configure_telemetry(application, settings)
    return application


app = create_app()
