"""The failures of the orders module, returned as values by its functions."""


class UnknownPromoCodeError(ValueError):
    """The promo code is not one the shop gives."""


class InvalidTransitionError(ValueError):
    """The order cannot move from its status to the requested one."""


class OrderNotFoundError(LookupError):
    """No order has the requested id."""
