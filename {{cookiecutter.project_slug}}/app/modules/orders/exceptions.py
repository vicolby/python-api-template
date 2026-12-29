"""The failures of the orders module, returned as values by its functions.

Each is an ``ApiError``, so a route raises the failure it was given and the
core's handlers answer it as a problem.
"""

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError


class UnknownPromoCodeError(UnprocessableError):
    """The promo code is not one the shop gives."""


class InvalidTransitionError(ConflictError):
    """The order cannot move from its status to the requested one."""


class OrderNotFoundError(NotFoundError):
    """No order has the requested id."""


class InvalidCursorError(UnprocessableError):
    """The cursor is not one this API gave out."""


class IdempotencyKeyReusedError(UnprocessableError):
    """The idempotency key already placed an order from another request."""
