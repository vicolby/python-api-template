"""How the notifications module reacts to events, with no orders module.

The events here are plain objects with the fields the handlers read: the
module needs nothing from the module that publishes them.
"""

import dataclasses
import uuid
from decimal import Decimal

import pytest

from app.modules.notifications.handlers import (
    handle_order_created,
    handle_order_status_changed,
)

ORDER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


@dataclasses.dataclass(frozen=True)
class Created:
    """The fields of an order-created event that the handler reads."""

    order_id: uuid.UUID
    customer_currency: str
    customer_total: Decimal


@dataclasses.dataclass(frozen=True)
class Changed:
    """The fields of an order-status-changed event that the handler reads."""

    order_id: uuid.UUID
    status: str


@pytest.mark.anyio
async def test_created_order_is_logged(log_messages: list[str]) -> None:
    """The event's order, amount and currency are observable in the log."""
    await handle_order_created(Created(ORDER_ID, "EUR", Decimal("34.97")))

    assert [
        message for message in log_messages if message.startswith("Order ")
    ] == [f"Order {ORDER_ID} placed: 34.97 EUR\n"]


@pytest.mark.anyio
async def test_status_changes_are_logged_in_order(
    log_messages: list[str],
) -> None:
    """Each event produces its own message with the new status."""
    await handle_order_status_changed(Changed(ORDER_ID, "paid"))
    await handle_order_status_changed(Changed(ORDER_ID, "shipped"))

    assert [
        message for message in log_messages if message.startswith("Order ")
    ] == [
        f"Order {ORDER_ID} is now paid\n",
        f"Order {ORDER_ID} is now shipped\n",
    ]
