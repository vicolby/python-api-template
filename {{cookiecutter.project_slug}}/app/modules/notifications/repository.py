"""The notifications table: reading and writing, with no rule of its own."""

import dataclasses
from typing import TYPE_CHECKING, final

from sqlalchemy import select

from app.modules.notifications.models import Notification
from app.modules.notifications.orm import NotificationRow

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class NotificationRepository:
    """Stores notifications through a session."""

    session: AsyncSession

    def add(self, notification: Notification) -> None:
        """Stage a new notification, written by the next ``commit``."""
        self.session.add(
            NotificationRow(
                id=notification.id,
                order_id=notification.order_id,
                message=notification.message,
            ),
        )

    async def list_for_order(self, order_id: uuid.UUID) -> list[Notification]:
        """Return the notifications of the order, the oldest first."""
        rows = await self.session.scalars(
            select(NotificationRow)
            .where(NotificationRow.order_id == order_id)
            .order_by(NotificationRow.created_at, NotificationRow.id),
        )
        return [
            Notification(id=row.id, order_id=row.order_id, message=row.message)
            for row in rows
        ]

    async def commit(self) -> None:
        """End the transaction, writing everything staged in it."""
        await self.session.commit()
