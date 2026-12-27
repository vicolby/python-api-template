"""The stateless greetings HTTP API."""

from http import HTTPStatus

from fastapi import APIRouter, HTTPException

from app.core.results import unwrap_or_raise
from app.modules.greetings.schemas import GreetingRead, GreetingRequest
from app.modules.greetings.service import greet

router = APIRouter(prefix="/greetings", tags=["greetings"])


@router.post(
    "",
    responses={
        HTTPStatus.UNPROCESSABLE_CONTENT: {"description": "The name is blank"},
    },
)
def create_greeting(request: GreetingRequest) -> GreetingRead:
    """Return a greeting or a validation error, storing nothing."""
    return unwrap_or_raise(
        greet(request.name)
        .map(GreetingRead.model_validate)
        .alt(
            lambda error: HTTPException(
                HTTPStatus.UNPROCESSABLE_CONTENT,
                str(error),
            ),
        ),
    )
