"""CORS: which web pages may call the API from a browser."""

from typing import TYPE_CHECKING

from starlette.middleware.cors import CORSMiddleware

if TYPE_CHECKING:
    from starlette.types import ASGIApp

    from app.core.config import Settings


def configure_cors(application: ASGIApp, settings: Settings) -> ASGIApp:
    """Answer cross-origin requests of the origins in the settings.

    With no origin listed, which is the default, the middleware is not added:
    a browser then refuses every cross-origin call, and a preflight request
    is answered like any other ``OPTIONS`` request, with a 405. Credentials
    are off unless the settings turn them on for listed origins.
    """
    if not settings.cors_allowed_origins:
        return application
    return CORSMiddleware(
        application,
        allow_origins=settings.cors_allowed_origins,
        allow_methods=settings.cors_allowed_methods,
        allow_headers=settings.cors_allowed_headers,
        allow_credentials=settings.cors_allow_credentials,
        expose_headers=settings.cors_expose_headers,
        max_age=settings.cors_max_age,
    )
