"""The notes HTTP API.

Each route maps the service's ``Result``: the success value to the response
schema with ``map``, the failure to an HTTP error with ``alt``, then unwraps.
"""

import uuid
from collections.abc import Sequence
from http import HTTPStatus

from fastapi import APIRouter, HTTPException

from app.core.results import unwrap_or_raise
from app.modules.notes.dependencies import NoteServiceDep
from app.modules.notes.schemas import NoteCreate, NoteRead

router = APIRouter(prefix="/notes", tags=["notes"])


@router.post(
    "",
    status_code=HTTPStatus.CREATED,
    responses={HTTPStatus.CONFLICT: {"description": "The title is taken"}},
)
def create_note(draft: NoteCreate, service: NoteServiceDep) -> NoteRead:
    """Create a note with a title no other note has."""
    return unwrap_or_raise(
        service.create(title=draft.title, body=draft.body)
        .map(NoteRead.model_validate)
        .alt(lambda error: HTTPException(HTTPStatus.CONFLICT, str(error))),
    )


@router.get(
    "/{note_id}",
    responses={HTTPStatus.NOT_FOUND: {"description": "No note has this id"}},
)
def get_note(note_id: uuid.UUID, service: NoteServiceDep) -> NoteRead:
    """Answer the note with this id."""
    return unwrap_or_raise(
        service.get(note_id)
        .map(NoteRead.model_validate)
        .alt(lambda error: HTTPException(HTTPStatus.NOT_FOUND, str(error))),
    )


@router.get("")
def list_notes(service: NoteServiceDep) -> Sequence[NoteRead]:
    """Answer every note, oldest first."""
    return [NoteRead.model_validate(note) for note in service.all_notes()]
