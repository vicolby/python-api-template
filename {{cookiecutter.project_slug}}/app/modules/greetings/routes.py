"""The stateless greetings HTTP API."""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from returns.pipeline import is_successful

from app.hub import MessageHub
from app.modules.greetings.schemas import GreetingRead, GreetingRequest
from app.modules.greetings.service import GreetingService

router = APIRouter(prefix="/greetings", tags=["greetings"])


def get_service() -> GreetingService:
    """Build the service, announcing its events on the hub."""
    return GreetingService(publish=MessageHub.publish)


@router.post(
    "",
    responses={
        HTTPStatus.UNPROCESSABLE_CONTENT: {"description": "The name is blank"},
    },
)
def create_greeting(
    request: GreetingRequest,
    service: Annotated[GreetingService, Depends(get_service)],
) -> GreetingRead:
    """Return a greeting or a validation error, storing nothing."""
    outcome = service.greet(request.name)
    if not is_successful(outcome):
        raise HTTPException(
            HTTPStatus.UNPROCESSABLE_CONTENT,
            str(outcome.failure()),
        )
    return GreetingRead.model_validate(outcome.unwrap())
