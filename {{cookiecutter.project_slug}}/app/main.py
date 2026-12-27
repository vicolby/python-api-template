"""The ASGI application: ``uvicorn app.main:app``."""

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.logs import configure_logging
from app.core.telemetry import configure_telemetry
from app.routes import api_router


def create_app() -> FastAPI:
    """Build the application from the settings, with logs and traces."""
    settings = get_settings()
    configure_logging(settings)
    application = FastAPI(title=settings.app_name, debug=settings.debug)
    application.include_router(api_router)
    configure_telemetry(application, settings)
    return application


app = create_app()
