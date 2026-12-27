"""Note business rules.

Every operation that can fail returns a ``Result``: callers handle the
failure as a value instead of catching an exception.
"""

import uuid
from typing import TYPE_CHECKING, final

from returns.result import Failure, Result, Success

from app.modules.notes.exceptions import (
    DuplicateNoteTitleError,
    NoteNotFoundError,
)
from app.modules.notes.models import Note

if TYPE_CHECKING:
    from collections.abc import Sequence


@final
class NoteService:
    """Creates and finds notes, keeping titles unique regardless of case.

    Notes live in memory, so they last as long as the service instance.
    """

    def __init__(self) -> None:
        """Start with no notes."""
        self._notes: dict[uuid.UUID, Note] = {}

    def create(
        self,
        *,
        title: str,
        body: str,
    ) -> Result[Note, DuplicateNoteTitleError]:
        """Store a new note, unless another note already has its title."""
        folded_title = title.casefold()
        if any(
            note.title.casefold() == folded_title
            for note in self._notes.values()
        ):
            return Failure(DuplicateNoteTitleError(title))
        note = Note(note_id=uuid.uuid4(), title=title, body=body)
        self._notes[note.note_id] = note
        return Success(note)

    def get(self, note_id: uuid.UUID) -> Result[Note, NoteNotFoundError]:
        """Find the note with this id."""
        note = self._notes.get(note_id)
        if note is None:
            return Failure(NoteNotFoundError(note_id))
        return Success(note)

    def all_notes(self) -> Sequence[Note]:
        """Return every note, oldest first."""
        return tuple(self._notes.values())
