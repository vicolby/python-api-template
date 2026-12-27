"""The note entity."""

import dataclasses
from typing import TYPE_CHECKING, final

if TYPE_CHECKING:
    import uuid


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Note:
    """A titled piece of text."""

    note_id: uuid.UUID
    title: str
    body: str
