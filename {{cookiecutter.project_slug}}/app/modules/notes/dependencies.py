"""How routes get the note service."""

import functools
from typing import Annotated

from fastapi import Depends

from app.modules.notes.service import NoteService


@functools.cache
def get_note_service() -> NoteService:
    """Return the note service shared by every request of this process."""
    return NoteService()


NoteServiceDep = Annotated[NoteService, Depends(get_note_service)]
