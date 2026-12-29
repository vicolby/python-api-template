"""Rate limiting of the requests of each client, per process.

``app/core/limiter.py`` decides, from the time and the client it is given;
this module reads the clock, the address and the headers, and answers.
"""

import dataclasses
import time
from http import HTTPStatus
from typing import TYPE_CHECKING, Final

from starlette.datastructures import Headers

from app.core.limiter import Policy, WindowStore, pick_client
from app.core.problems import problem_response
from app.core.security_headers import route_path

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI
    from starlette.types import ASGIApp, Receive, Scope, Send

    from app.core.config import Settings

RETRY_AFTER_HEADER: Final = "Retry-After"
# The probes of a platform: limiting them would restart or unroute a healthy
# service, and they come from one address.
EXEMPT_PATH: Final = "/health"
REFUSED_DETAIL: Final = "Too many requests: try again later."


def is_exempt(path: str) -> bool:
    """Tell the health routes, which are never limited, from the rest."""
    return path == EXEMPT_PATH or path.startswith(f"{EXEMPT_PATH}/")


@dataclasses.dataclass(frozen=True, slots=True)
class RateLimitMiddleware:
    """Refuse a client's requests over its limit with a 429 problem.

    A client is told by the server-reported address, or by the last address
    in the header of ``proxy_header``, which only a proxy you trust may set.
    See README.md#rate-limiting for proxy trust requirements.
    The 429 has ``Retry-After``, the seconds until the count starts again.
    The health routes are never limited. ``clock`` is where the time comes
    from.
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
        if decision.allowed:
            await self.app(scope, receive, send)
            return
        response = problem_response(
            HTTPStatus.TOO_MANY_REQUESTS,
            detail=REFUSED_DETAIL,
            headers={RETRY_AFTER_HEADER: str(decision.reset)},
        )
        await response(scope, receive, send)

    def client_of(self, scope: Scope) -> str:
        """Name the client of a request, by its key in the store."""
        peer = scope.get("client")
        proxied = None
        if self.proxy_header:
            lines = Headers(scope=scope).getlist(self.proxy_header)
            proxied = ",".join(lines)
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
