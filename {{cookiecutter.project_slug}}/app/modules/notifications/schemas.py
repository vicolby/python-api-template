"""What the notifications API answers."""

import uuid

from app.core.schemas import BaseSchema


class NotificationRead(BaseSchema):
    """A message the customer of an order was sent."""

    id: uuid.UUID
    order_id: uuid.UUID
    message: str
