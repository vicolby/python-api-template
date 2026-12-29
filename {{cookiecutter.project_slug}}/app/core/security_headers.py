"""Security headers, on every HTTP response."""

import dataclasses
from typing import TYPE_CHECKING, Final

from starlette.datastructures import MutableHeaders

if TYPE_CHECKING:
    from fastapi import FastAPI
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

    from app.core.config import Settings

# A JSON API renders nothing: no source, no frame, no base, no form.
API_POLICY: Final = (
    "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
    "form-action 'none'"
)
# Swagger UI and ReDoc load their scripts and styles from a CDN, and start
# with an inline script, so their pages need a policy of their own.
DOCS_POLICY: Final = (
    "default-src 'none'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net "
    "https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; "
    "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly; "
    "connect-src 'self'; worker-src blob:; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)
FIXED_HEADERS: Final = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
)
CONTENT_SECURITY_POLICY: Final = "Content-Security-Policy"
STRICT_TRANSPORT_SECURITY: Final = "Strict-Transport-Security"


def route_path(scope: Scope) -> str:
    """Return the path of the request below the root path of the app."""
    path: str = scope["path"]
    root_path: str = scope.get("root_path", "")
    if path == root_path or path.startswith(f"{root_path}/"):
        return path.removeprefix(root_path)
    return path


@dataclasses.dataclass(frozen=True, slots=True)
class SecuredResponse:
    """The headers a response gets, set on the start of the response."""

    send: Send
    headers: tuple[tuple[str, str], ...]

    async def respond(self, message: Message) -> None:
        """Send a message of the response, with the headers on its start.

        A header the response set itself is kept.
        """
        if message["type"] == "http.response.start":
            message.setdefault("headers", [])
            headers = MutableHeaders(scope=message)
            for name, text in self.headers:
                headers.setdefault(name, text)
        await self.send(message)


@dataclasses.dataclass(frozen=True, slots=True)
class SecurityHeadersMiddleware:
    """Add the security headers to each response, unless it set them.

    ``Strict-Transport-Security`` is sent when ``hsts_max_age`` is given. The
    documentation pages in ``docs_paths`` get ``DOCS_POLICY`` and every other
    response gets ``API_POLICY``.
    """

    app: ASGIApp
    hsts_max_age: int | None
    docs_paths: frozenset[str]

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Serve an HTTP request, with the headers on its response."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        secured = SecuredResponse(send, self.headers_of(route_path(scope)))
        await self.app(scope, receive, secured.respond)

    def headers_of(self, path: str) -> tuple[tuple[str, str], ...]:
        """List the headers of a response to the path."""
        policy = DOCS_POLICY if path in self.docs_paths else API_POLICY
        headers = (*FIXED_HEADERS, (CONTENT_SECURITY_POLICY, policy))
        if self.hsts_max_age is None:
            return headers
        return (
            *headers,
            (STRICT_TRANSPORT_SECURITY, f"max-age={self.hsts_max_age}"),
        )


def configure_security_headers(
    application: FastAPI,
    settings: Settings,
    app: ASGIApp,
) -> ASGIApp:
    """Add the security headers to the responses of the application."""
    docs_paths = (
        application.docs_url,
        application.redoc_url,
        application.swagger_ui_oauth2_redirect_url,
    )
    return SecurityHeadersMiddleware(
        app,
        hsts_max_age=settings.hsts_max_age if settings.hsts_enabled else None,
        docs_paths=frozenset(path for path in docs_paths if path),
    )
