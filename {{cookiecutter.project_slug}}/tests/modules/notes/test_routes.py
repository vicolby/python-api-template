"""The notes HTTP API."""

import uuid
from http import HTTPStatus
from typing import TYPE_CHECKING, Final

from pydantic import TypeAdapter

from app.modules.notes.schemas import NoteRead

if TYPE_CHECKING:
    import httpx2
    from fastapi.testclient import TestClient

NOTES_URL: Final = "/notes"


def _create(client: TestClient, title: str, body: str = "") -> httpx2.Response:
    """Post a note."""
    return client.post(NOTES_URL, json={"title": title, "body": body})


def test_create_note_answers_created(client: TestClient) -> None:
    """Posting a note answers 201 with the stored note."""
    response = _create(client, "Groceries", "Milk")

    assert response.status_code == HTTPStatus.CREATED
    assert NoteRead.model_validate_json(response.content).body == "Milk"


def test_created_note_can_be_fetched(client: TestClient) -> None:
    """A created note is served at its id."""
    created = NoteRead.model_validate_json(_create(client, "Groceries").content)

    response = client.get(f"{NOTES_URL}/{created.note_id}")

    assert NoteRead.model_validate_json(response.content) == created


def test_unknown_note_answers_not_found(client: TestClient) -> None:
    """An id nobody created answers 404."""
    response = client.get(f"{NOTES_URL}/{uuid.uuid4()}")

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_taken_title_answers_conflict(client: TestClient) -> None:
    """A second note with a taken title answers 409."""
    _create(client, "Groceries")

    response = _create(client, "groceries")

    assert response.status_code == HTTPStatus.CONFLICT


def test_blank_title_answers_unprocessable(client: TestClient) -> None:
    """A title of only whitespace is rejected before the service sees it."""
    response = _create(client, "  ")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT


def test_list_notes_answers_every_note(client: TestClient) -> None:
    """Listing answers the created notes, oldest first."""
    _create(client, "First")
    _create(client, "Second")

    response = client.get(NOTES_URL)

    notes = TypeAdapter(list[NoteRead]).validate_json(response.content)
    assert [note.title for note in notes] == ["First", "Second"]
