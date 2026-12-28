"""How the notifications module reacts to events, with no orders module.

The events here are plain objects with the fields the handlers read: the
module needs nothing from the module that publishes them.
"""

import dataclasses
import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from app.db.engine import dispose_engine, get_session_factory
from app.modules.notifications.handlers import (
    handle_order_created,
    handle_order_status_changed,
)
from app.modules.notifications.repository import NotificationRepository

if TYPE_CHECKING:
    from app.modules.notifications.models import Notification

pytestmark = pytest.mark.docker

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


async def notifications_of(order_id: uuid.UUID) -> list[Notification]:
    """Read the notifications of the order, in a session of its own."""
    async with get_session_factory()() as session:
        return await NotificationRepository(session).list_for_order(order_id)


@pytest.mark.anyio
@pytest.mark.usefixtures("migrated_database")
async def test_created_order_is_recorded() -> None:
    """The customer is told the order was placed, once."""
    await handle_order_created(Created(ORDER_ID, "EUR", Decimal("34.97")))

    notifications = await notifications_of(ORDER_ID)
    await dispose_engine()

    assert [line.message for line in notifications] == [
        f"Order {ORDER_ID} placed: 34.97 EUR",
    ]


@pytest.mark.anyio
@pytest.mark.usefixtures("migrated_database")
async def test_status_changes_are_recorded_in_order() -> None:
    """Each change is told, the oldest first, and others' orders are apart."""
    await handle_order_status_changed(Changed(ORDER_ID, "paid"))
    await handle_order_status_changed(Changed(ORDER_ID, "shipped"))
    await handle_order_status_changed(Changed(uuid.uuid4(), "cancelled"))

    notifications = await notifications_of(ORDER_ID)
    await dispose_engine()

    assert [line.message for line in notifications] == [
        f"Order {ORDER_ID} is now paid",
        f"Order {ORDER_ID} is now shipped",
    ]


@pytest.mark.anyio
@pytest.mark.usefixtures("migrated_database")
async def test_recording_is_logged_without_the_message(
    log_messages: list[str],
) -> None:
    """The log names the order, and not what the customer was told."""
    await handle_order_created(Created(ORDER_ID, "EUR", Decimal("34.97")))
    await dispose_engine()

    assert log_messages == [f"Notification recorded for order {ORDER_ID}\n"]
