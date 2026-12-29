"""Pure rules of what a notification says."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import uuid
    from decimal import Decimal


def order_created_message(
    order_id: uuid.UUID,
    currency: str,
    total: Decimal,
) -> str:
    """Tell the customer the order was placed, and what it costs."""
    return f"Order {order_id} placed: {total} {currency}"


def order_status_changed_message(order_id: uuid.UUID, status: str) -> str:
    """Tell the customer the order has a new status."""
    return f"Order {order_id} is now {status}"
