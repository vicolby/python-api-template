"""Request ids and the access log, around every HTTP request."""

import dataclasses
import re
import time
import uuid
from typing import TYPE_CHECKING, Final

from loguru import logger
from opentelemetry import trace
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER: Final = "X-Request-ID"
# What a request id from a caller may look like: it ends up in every log
# line, so spaces, newlines and long values are not trusted.
REQUEST_ID_PATTERN: Final = re.compile(r"[A-Za-z0-9._-]{1,128}")
INTERNAL_ERROR: Final = 500
MILLISECONDS: Final = 1000


def pick_request_id(sent: str | None) -> str:
    """Return the id the caller sent, if it is safe, or a new one."""
    if sent is not None and REQUEST_ID_PATTERN.fullmatch(sent):
        return sent
    return uuid.uuid4().hex


@dataclasses.dataclass(slots=True)
class Exchange:
    """One request and its answer, as far as the answer is known."""

    request_id: str
    send: Send
    started: float = dataclasses.field(default_factory=time.perf_counter)
    status: int | None = None

    async def respond(self, message: Message) -> None:
        """Send a message of the response, with the request id in its head."""
        if message["type"] == "http.response.start":
            self.status = message["status"]
            message.setdefault("headers", [])
            MutableHeaders(scope=message)[REQUEST_ID_HEADER] = self.request_id
        await self.send(message)


class RequestContextMiddleware:
    """Give each request an id and log one access record for it.

    The id is the request's ``X-Request-ID`` header or a new one. It is bound
    to every log record of the request, and returned in the response header.
    The access record has the method, the route template, the status and
    the duration. Bodies, headers, query strings and raw paths are never
    logged.
    """

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the application."""
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Serve an HTTP request inside its logging context."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        exchange = Exchange(
            pick_request_id(Headers(scope=scope).get(REQUEST_ID_HEADER)),
            send,
        )
        with logger.contextualize(request_id=exchange.request_id):
            await self.serve(exchange, scope, receive)

    async def serve(
        self,
        exchange: Exchange,
        scope: Scope,
        receive: Receive,
    ) -> None:
        """Pass the request on, and answer 500 if the application crashes.

        The answer is made here, inside the logging context, so that the
        traceback is logged with the request id and the response carries it.
        """
        try:
            await self.app(scope, receive, exchange.respond)
        except Exception as exc:
            logger.exception("Unhandled exception")
            if exchange.status is not None:
                raise
            span = trace.get_current_span()
            if span.is_recording():
                span.record_exception(exc)
                span.set_status(
                    trace.Status(
                        trace.StatusCode.ERROR,
                        f"{type(exc).__name__}: {exc}",
                    ),
                )
            await PlainTextResponse(
                "Internal Server Error",
                status_code=INTERNAL_ERROR,
            )(scope, receive, exchange.respond)
        finally:
            log_access(scope, exchange)


def log_access(scope: Scope, exchange: Exchange) -> None:
    """Log the one access record of a request that was answered."""
    if exchange.status is None:
        return
    route = getattr(scope.get("route"), "path", None)
    seconds = time.perf_counter() - exchange.started
    duration_ms = round(seconds * MILLISECONDS, 2)
    logger.bind(
        method=scope["method"],
        route=route,
        status=exchange.status,
        duration_ms=duration_ms,
    ).info(
        "{} {} {}",
        scope["method"],
        route or "-",
        exchange.status,
    )
