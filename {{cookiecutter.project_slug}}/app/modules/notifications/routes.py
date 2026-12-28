"""The notifications HTTP API."""

import uuid

from fastapi import APIRouter

from app.modules.notifications.dependencies import NotificationServiceDep
from app.modules.notifications.schemas import NotificationRead

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
async def list_notifications(
    order_id: uuid.UUID,
    service: NotificationServiceDep,
) -> list[NotificationRead]:
    """Answer what the customer of the order was told, the oldest first."""
    notifications = await service.list_for_order(order_id)
    return [
        NotificationRead.model_validate(notification)
        for notification in notifications
    ]
