"""What the greetings routes depend on, built for each request."""

from typing import Annotated

from fastapi import Depends

from app.hub import MessageHub
from app.modules.greetings.service import GreetingService


def get_service() -> GreetingService:
    """Build the service, announcing its events on the hub."""
    return GreetingService(publish=MessageHub.publish)


GreetingServiceDep = Annotated[GreetingService, Depends(get_service)]
"""The service, as a route parameter: ``service: GreetingServiceDep``."""
