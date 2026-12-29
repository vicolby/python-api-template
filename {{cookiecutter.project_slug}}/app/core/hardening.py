"""CORS and security headers around the complete HTTP application."""

import functools
from typing import TYPE_CHECKING, override

from fastapi import FastAPI

from app.core.cors import configure_cors
from app.core.security_headers import configure_security_headers

if TYPE_CHECKING:
    from collections.abc import Mapping

    from starlette.types import ASGIApp, Lifespan, Receive, Scope, Send

    from app.core.config import Settings
    from app.core.exception_handlers import ExceptionHandler


class HardenedApplication(FastAPI):
    """FastAPI, with the HTTP policies outside its error renderer.

    The framework renders an unhandled exception in its outermost middleware,
    which ``add_middleware`` cannot wrap, so the policies wrap the complete
    ASGI entry point, and those responses carry them too.
    """

    def __init__(
        self,
        settings: Settings,
        lifespan: Lifespan[FastAPI],
        exception_handlers: Mapping[int | type[Exception], ExceptionHandler],
    ) -> None:
        """Build the framework from the settings, then wrap it in policies."""
        super().__init__(
            title=settings.app_name,
            debug=settings.debug,
            lifespan=lifespan,
            exception_handlers=dict(exception_handlers),
        )
        self.http_app = configure_hardening(
            self,
            settings,
            functools.partial(FastAPI.__call__, self),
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
