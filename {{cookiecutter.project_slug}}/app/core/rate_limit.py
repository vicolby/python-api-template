"""Rate limiting of the requests of each client, per process.

``app/core/limiter.py`` decides, from the time and the client it is given;
this module reads the clock, the address and the headers, and answers.
"""

import dataclasses
import time
from http import HTTPStatus
from typing import TYPE_CHECKING, Final

from starlette.datastructures import Headers, MutableHeaders

from app.core.limiter import (
    Decision,
    Policy,
    WindowStore,
    pick_client,
)
from app.core.problems import problem_response
from app.core.security_headers import route_path

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

    from app.core.config import Settings

LIMIT_HEADER: Final = "RateLimit-Limit"
REMAINING_HEADER: Final = "RateLimit-Remaining"
RESET_HEADER: Final = "RateLimit-Reset"
RETRY_AFTER_HEADER: Final = "Retry-After"
# The probes of a platform: limiting them would restart or unroute a healthy
# service, and they come from one address.
EXEMPT_PATH: Final = "/health"
REFUSED_DETAIL: Final = "Too many requests: try again later."


def is_exempt(path: str) -> bool:
    """Tell the health routes, which are never limited, from the rest."""
    return path == EXEMPT_PATH or path.startswith(f"{EXEMPT_PATH}/")


def limit_headers(decision: Decision) -> dict[str, str]:
    """List the headers that tell a client where it stands."""
    return {
        LIMIT_HEADER: str(decision.limit),
        REMAINING_HEADER: str(decision.remaining),
        RESET_HEADER: str(decision.reset),
    }


@dataclasses.dataclass(frozen=True, slots=True)
class LimitedResponse:
    """The headers of the limit, set on the start of a response."""

    send: Send
    headers: dict[str, str]

    async def respond(self, message: Message) -> None:
        """Send a message of the response, with the headers on its start."""
        if message["type"] == "http.response.start":
            message.setdefault("headers", [])
            headers = MutableHeaders(scope=message)
            for name, text in self.headers.items():
                headers[name] = text
        await self.send(message)


@dataclasses.dataclass(frozen=True, slots=True)
class RateLimitMiddleware:
    """Refuse a client's requests over its limit with a 429 problem.

    A client is told by its connection's address, or by the last address in
    the header of ``proxy_header``, which only a proxy you trust may set.
    Every answer, the 429 included, says the limit, what is left of it and
    the seconds until it starts again. The 429 also has ``Retry-After``. The
    health routes are never limited. ``clock`` is where the time comes from.
    """

    app: ASGIApp
    store: WindowStore
    proxy_header: str | None = None
    clock: Callable[[], float] = time.monotonic

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Serve an HTTP request, unless its client is over its limit."""
        if scope["type"] != "http" or is_exempt(route_path(scope)):
            await self.app(scope, receive, send)
            return
        decision = self.store.hit(self.client_of(scope), self.clock())
        headers = limit_headers(decision)
        if decision.allowed:
            limited = LimitedResponse(send, headers)
            await self.app(scope, receive, limited.respond)
            return
        headers[RETRY_AFTER_HEADER] = str(decision.reset)
        response = problem_response(
            HTTPStatus.TOO_MANY_REQUESTS,
            detail=REFUSED_DETAIL,
            headers=headers,
        )
        await response(scope, receive, send)

    def client_of(self, scope: Scope) -> str:
        """Name the client of a request, by its key in the store."""
        peer = scope.get("client")
        proxied = None
        if self.proxy_header:
            proxied = Headers(scope=scope).get(self.proxy_header)
        return pick_client(peer[0] if peer else None, proxied)


def configure_rate_limit(application: FastAPI, settings: Settings) -> None:
    """Limit the requests of each client, if the settings turn it on.

    The limiter is added inside the request context, so that a refused
    request has its id and its access record, and inside the CORS and
    security headers of ``app/core/hardening.py``, so that a browser can read
    the 429. Each application counts on its own, in its own memory.
    """
    if not settings.rate_limit_enabled:
        return
    policy = Policy(
        limit=settings.rate_limit_requests,
        window=settings.rate_limit_window,
        max_clients=settings.rate_limit_max_clients,
    )
    application.add_middleware(
        RateLimitMiddleware,
        store=WindowStore(policy),
        proxy_header=settings.rate_limit_proxy_header,
    )
