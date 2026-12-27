"""The ASGI application: ``uvicorn app.main:app``."""

from fastapi import FastAPI

from app.core.config import get_settings
from app.routes import api_router


def create_app() -> FastAPI:
    """Build the application from the settings."""
    settings = get_settings()
    application = FastAPI(title=settings.app_name, debug=settings.debug)
    application.include_router(api_router)
    return application


app = create_app()
