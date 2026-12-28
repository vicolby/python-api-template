"""The stateless greetings HTTP API."""

from http import HTTPStatus

from fastapi import APIRouter, HTTPException
from returns.pipeline import is_successful

from app.modules.greetings.dependencies import GreetingServiceDep
from app.modules.greetings.schemas import GreetingRead, GreetingRequest

router = APIRouter(prefix="/greetings", tags=["greetings"])


@router.post(
    "",
    responses={
        HTTPStatus.UNPROCESSABLE_CONTENT: {"description": "The name is blank"},
    },
)
def create_greeting(
    request: GreetingRequest,
    service: GreetingServiceDep,
) -> GreetingRead:
    """Return a greeting or a validation error, storing nothing."""
    outcome = service.greet(request.name)
    if not is_successful(outcome):
        raise HTTPException(
            HTTPStatus.UNPROCESSABLE_CONTENT,
            str(outcome.failure()),
        )
    return GreetingRead.model_validate(outcome.unwrap())
