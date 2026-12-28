"""How notifications react to the events listed in ``app/hub.py``."""

from typing import TYPE_CHECKING

from loguru import logger

from app.modules.notifications import domain

if TYPE_CHECKING:
    from app.modules.notifications.models import (
        OrderCreatedFields,
        OrderStatusChangedFields,
    )


async def handle_order_created(event: OrderCreatedFields) -> None:
    """Log that the order was placed and what it costs."""
    logger.info(
        domain.order_created_message(
            event.order_id,
            event.customer_currency,
            event.customer_total,
        ),
    )


async def handle_order_status_changed(event: OrderStatusChangedFields) -> None:
    """Log the order's new status."""
    logger.info(
        domain.order_status_changed_message(event.order_id, event.status),
    )
