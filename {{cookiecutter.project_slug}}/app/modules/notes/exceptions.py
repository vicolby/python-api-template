"""Why a note operation can fail.

The service returns these inside ``Failure`` instead of raising them.
"""

from typing import TYPE_CHECKING, final, override

if TYPE_CHECKING:
    import uuid


@final
class NoteNotFoundError(Exception):
    """No note has the requested id."""

    def __init__(self, note_id: uuid.UUID) -> None:
        """Remember the id that was not found."""
        super().__init__(note_id)
        self.note_id = note_id

    @override
    def __str__(self) -> str:
        """Describe the failure for a client."""
        return f"No note has the id {self.note_id}"


@final
class DuplicateNoteTitleError(Exception):
    """Another note already has this title."""

    def __init__(self, title: str) -> None:
        """Remember the title that is taken."""
        super().__init__(title)
        self.title = title

    @override
    def __str__(self) -> str:
        """Describe the failure for a client."""
        return f"A note titled {self.title!r} already exists"
