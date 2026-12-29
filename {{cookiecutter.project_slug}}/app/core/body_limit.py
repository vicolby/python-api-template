"""A limit on the size of a request body."""

import dataclasses
from http import HTTPStatus
from typing import TYPE_CHECKING

from fastapi import HTTPException

from app.core.problems import problem_response

if TYPE_CHECKING:
    from fastapi import FastAPI
    from starlette.types import ASGIApp, Message, Receive, Scope, Send

    from app.core.config import Settings


def too_large_detail(limit: int) -> str:
    """Tell the caller how large a body may be."""
    return f"The request body must not be larger than {limit} bytes."


@dataclasses.dataclass(slots=True)
class CountedBody:
    """The body of a request, which fails once it passes the limit."""

    receive: Receive
    limit: int
    size: int = 0

    async def __call__(self) -> Message:
        """Give the next message of the request, and count its body.

        The error is an ``HTTPException``, which FastAPI passes on as it is,
        so that the handlers answer it as a 413 problem.
        """
        message = await self.receive()
        if message["type"] == "http.request":
            self.size += len(message.get("body", b""))
            if self.size > self.limit:
                raise HTTPException(
                    HTTPStatus.CONTENT_TOO_LARGE,
                    too_large_detail(self.limit),
                )
        return message


@dataclasses.dataclass(frozen=True, slots=True)
class BodyLimitMiddleware:
    """Answer a 413 problem to a request body of more than ``limit`` bytes.

    A request that declares a longer ``Content-Length`` is refused before
    its body is read. A body with no declared length, or a shorter one, is
    counted as the application reads it, so that it fails as it passes the
    limit rather than after it is all in memory.
    """

    app: ASGIApp
    limit: int

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        """Serve an HTTP request whose body is within the limit."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.limit:
            response = problem_response(
                HTTPStatus.CONTENT_TOO_LARGE,
                detail=too_large_detail(self.limit),
            )
            await response(scope, receive, send)
            return
        await self.app(scope, CountedBody(receive, self.limit), send)


def configure_body_limit(application: FastAPI, settings: Settings) -> None:
    """Limit the request bodies of the application."""
    application.add_middleware(
        BodyLimitMiddleware,
        limit=settings.max_body_bytes,
    )
