"""How routes get the note service."""

from app.modules.notes.dependencies import get_note_service


def test_every_request_shares_one_service() -> None:
    """The service, and so its notes, lives as long as the process."""
    assert get_note_service() is get_note_service()
