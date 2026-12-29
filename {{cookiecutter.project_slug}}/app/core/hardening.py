"""The HTTP hardening of the application: body limit, CORS, headers."""

from typing import TYPE_CHECKING

from app.core.body_limit import configure_body_limit
from app.core.cors import configure_cors
from app.core.security_headers import configure_security_headers

if TYPE_CHECKING:
    from fastapi import FastAPI

    from app.core.config import Settings


def configure_hardening(application: FastAPI, settings: Settings) -> None:
    """Add the middleware that guards the application's HTTP surface.

    Middleware wraps the routes in the order it is added, the last one
    outermost, so these are added from the inside out: the body limit,
    CORS, then the security headers. A 413 or a refused preflight is
    answered inside the security headers, and a 413 inside CORS too, so
    that a browser page can read it.
    """
    configure_body_limit(application, settings)
    configure_cors(application, settings)
    configure_security_headers(application, settings)
