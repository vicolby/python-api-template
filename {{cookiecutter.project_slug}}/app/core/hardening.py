"""CORS and security headers around the complete HTTP application."""

from typing import TYPE_CHECKING

from app.core.cors import configure_cors
from app.core.security_headers import configure_security_headers

if TYPE_CHECKING:
    from fastapi import FastAPI
    from starlette.types import ASGIApp

    from app.core.config import Settings


def configure_hardening(
    application: FastAPI,
    settings: Settings,
    app: ASGIApp,
) -> ASGIApp:
    """Wrap framework error responses and preflights in the HTTP policies."""
    return configure_security_headers(
        application,
        settings,
        configure_cors(app, settings),
    )
