"""The notifications shell: keep what the customer was told."""

import dataclasses
import uuid
from typing import TYPE_CHECKING, final

from app.modules.notifications.models import Notification

if TYPE_CHECKING:
    from app.modules.notifications.repository import NotificationRepository


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class NotificationService:
    """Records notifications and lists them."""

    repository: NotificationRepository

    async def record(
        self, *, order_id: uuid.UUID, message: str
    ) -> Notification:
        """Keep a notification of the order, committing it."""
        notification = Notification(
            id=uuid.uuid4(),
            order_id=order_id,
            message=message,
        )
        self.repository.add(notification)
        await self.repository.commit()
        return notification

    async def list_for_order(self, order_id: uuid.UUID) -> list[Notification]:
        """Return the notifications of the order, the oldest first."""
        return await self.repository.list_for_order(order_id)
