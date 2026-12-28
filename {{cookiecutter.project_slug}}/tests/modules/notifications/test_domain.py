"""What notifications say: pure functions, tested with plain values."""

import uuid
from decimal import Decimal

from app.modules.notifications.domain import (
    order_created_message,
    order_status_changed_message,
)

ORDER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


def test_placed_order_message_says_what_it_costs() -> None:
    """The customer reads the order, the total and the currency."""
    assert order_created_message(ORDER_ID, "EUR", Decimal("34.97")) == (
        "Order 11111111-1111-4111-8111-111111111111 placed: 34.97 EUR"
    )


def test_status_message_says_the_new_status() -> None:
    """The customer reads the order and what became of it."""
    assert order_status_changed_message(ORDER_ID, "shipped") == (
        "Order 11111111-1111-4111-8111-111111111111 is now shipped"
    )
