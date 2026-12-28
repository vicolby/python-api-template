"""The failures a caller hears about, each with its HTTP status.

A module's own exceptions subclass one of these, so that the handlers in
``app/core/exception_handlers.py`` answer them all in one format, and no
route maps a failure to a response itself. The classes hold no IO, so
``domain.py`` may import them.
"""

from http import HTTPStatus
from typing import ClassVar


class ApiError(Exception):
    """The base of every failure that has an HTTP status.

    Subclass one of the failures below rather than this class: it has no
    status of its own. The message of the exception is sent to the caller as
    the detail of the problem, so it never holds anything private: a subclass
    that cannot promise that overrides ``detail``.
    """

    status: ClassVar[HTTPStatus]

    @property
    def detail(self) -> str:
        """Say what the caller is told, which a subclass may change."""
        return str(self)


class NotFoundError(ApiError):
    """The thing the caller asked for does not exist."""

    status = HTTPStatus.NOT_FOUND


class ConflictError(ApiError):
    """The request clashes with the current state of the thing."""

    status = HTTPStatus.CONFLICT


class UnprocessableError(ApiError):
    """The request is well formed, but its content cannot be acted on."""

    status = HTTPStatus.UNPROCESSABLE_CONTENT


class BadGatewayError(ApiError):
    """A service this one depends on failed."""

    status = HTTPStatus.BAD_GATEWAY


class UnavailableError(ApiError):
    """The service cannot answer right now, but may later."""

    status = HTTPStatus.SERVICE_UNAVAILABLE
