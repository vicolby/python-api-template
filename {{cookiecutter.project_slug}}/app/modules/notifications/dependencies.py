"""What the notifications routes depend on, built for each request."""

from typing import Annotated

from fastapi import Depends

from app.db.engine import SessionDep
from app.modules.notifications.repository import NotificationRepository
from app.modules.notifications.service import NotificationService


def get_service(session: SessionDep) -> NotificationService:
    """Build the service on the request's session."""
    return NotificationService(NotificationRepository(session))


NotificationServiceDep = Annotated[NotificationService, Depends(get_service)]
"""The service, as a route parameter: ``service: NotificationServiceDep``."""
