"""What the notification handlers need to know of an event.

This module never imports the module that publishes an event. A handler
types the event it receives with a protocol that lists only the fields it
reads, so the event class itself, ``OrderCreated`` in ``app/hub.py``, stays
the business of the publisher and the hub.
"""

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import uuid
    from decimal import Decimal


class OrderCreatedFields(Protocol):
    """What an order-created event tells: the order and its total."""

    @property
    def order_id(self) -> uuid.UUID:
        """The order that was placed."""

    @property
    def customer_currency(self) -> str:
        """The currency the customer sees the total in."""

    @property
    def customer_total(self) -> Decimal:
        """The total, in the customer's currency."""


class OrderStatusChangedFields(Protocol):
    """What an order-status-changed event tells: the order and its status."""

    @property
    def order_id(self) -> uuid.UUID:
        """The order that changed."""

    @property
    def status(self) -> str:
        """The status the order has now."""
