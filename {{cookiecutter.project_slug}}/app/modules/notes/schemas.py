"""What the notes API reads and answers."""

import uuid
from typing import Annotated, Final

from pydantic import StringConstraints

from app.core.schemas import BaseSchema

TITLE_MAX_LENGTH: Final = 200


class NoteCreate(BaseSchema):
    """A note to create."""

    title: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=TITLE_MAX_LENGTH,
        ),
    ]
    body: str


class NoteRead(BaseSchema):
    """A stored note."""

    note_id: uuid.UUID
    title: str
    body: str
