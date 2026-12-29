"""Routes that fail the way the service's modules do, for the problem tests."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.exceptions import (
    BadGatewayError,
    ConflictError,
    NotFoundError,
    UnavailableError,
    UnprocessableError,
)

router = APIRouter()


class Note(BaseModel):
    """A body to validate."""

    title: str
    pages: int


@router.post("/notes")
def write_note(note: Note) -> Note:
    """Answer the note it was given."""
    return note


@router.get("/problems/not-found")
def not_found() -> None:
    """Fail as a thing that is missing."""
    message = "No thing 7"
    raise NotFoundError(message)


@router.get("/problems/conflict")
def conflict() -> None:
    """Fail as a request that clashes with the state."""
    message = "The thing is closed"
    raise ConflictError(message)


@router.get("/problems/unprocessable")
def unprocessable() -> None:
    """Fail as a request that cannot be acted on."""
    message = "The thing is odd"
    raise UnprocessableError(message)


@router.get("/problems/bad-gateway")
def bad_gateway() -> None:
    """Fail because a service behind this one failed."""
    message = "Backend is down"
    raise BadGatewayError(message) from ConnectionError("db.internal:5432")


@router.get("/problems/unavailable")
def unavailable() -> None:
    """Fail as a service that cannot answer, with no cause behind it."""
    message = "Try later"
    raise UnavailableError(message)
