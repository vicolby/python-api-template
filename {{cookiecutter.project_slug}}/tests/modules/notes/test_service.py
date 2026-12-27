"""The note service, tested through its interface."""

import uuid
from typing import Final

from returns.pipeline import is_successful

from app.modules.notes.service import NoteService

TITLE: Final = "Groceries"
BODY: Final = "Milk"


def test_create_returns_the_new_note() -> None:
    """A created note carries the given title and body."""
    note = NoteService().create(title=TITLE, body=BODY).unwrap()

    assert (note.title, note.body) == (TITLE, BODY)


def test_get_finds_a_created_note() -> None:
    """A created note can be fetched by its id."""
    service = NoteService()
    note = service.create(title=TITLE, body=BODY).unwrap()

    assert service.get(note.note_id).unwrap() == note


def test_get_fails_for_an_unknown_id() -> None:
    """Fetching an id nobody created is a failure, not an exception."""
    unknown_id = uuid.uuid4()

    error = NoteService().get(unknown_id).failure()

    assert error.note_id == unknown_id


def test_create_fails_for_a_taken_title() -> None:
    """Titles are unique, ignoring case."""
    service = NoteService()
    service.create(title=TITLE, body=BODY).unwrap()

    error = service.create(title=TITLE.upper(), body="Eggs").failure()

    assert error.title == TITLE.upper()


def test_failed_create_stores_nothing() -> None:
    """A rejected note is not listed."""
    service = NoteService()
    service.create(title=TITLE, body=BODY).unwrap()

    service.create(title=TITLE.lower(), body="Eggs")

    assert [note.body for note in service.all_notes()] == [BODY]


def test_all_notes_keeps_creation_order() -> None:
    """Notes are listed oldest first."""
    service = NoteService()
    for title in ("First", "Second", "Third"):
        assert is_successful(service.create(title=title, body=""))

    assert [note.title for note in service.all_notes()] == [
        "First",
        "Second",
        "Third",
    ]
