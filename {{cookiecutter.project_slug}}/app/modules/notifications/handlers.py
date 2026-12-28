"""How the notifications module reacts to events from other modules.

Each handler is listed in ``app/hub.py`` against the event it reacts to. A
handler works in a session of its own: the publisher has already committed,
so the notification is a reaction in its own transaction.
"""

from typing import TYPE_CHECKING

from loguru import logger

from app.db.engine import get_session_factory
from app.modules.notifications import domain
from app.modules.notifications.repository import NotificationRepository
from app.modules.notifications.service import NotificationService

if TYPE_CHECKING:
    import uuid

    from app.modules.notifications.models import (
        OrderCreatedFields,
        OrderStatusChangedFields,
    )


async def record_notification(order_id: uuid.UUID, message: str) -> None:
    """Keep the notification of the order, in a transaction of its own."""
    async with get_session_factory()() as session:
        service = NotificationService(NotificationRepository(session))
        await service.record(order_id=order_id, message=message)
    logger.info("Notification recorded for order {order_id}", order_id=order_id)


async def handle_order_created(event: OrderCreatedFields) -> None:
    """Tell the customer the order was placed."""
    await record_notification(
        event.order_id,
        domain.order_created_message(
            event.order_id,
            event.customer_currency,
            event.customer_total,
        ),
    )


async def handle_order_status_changed(event: OrderStatusChangedFields) -> None:
    """Tell the customer the order has a new status."""
    await record_notification(
        event.order_id,
        domain.order_status_changed_message(event.order_id, event.status),
    )
