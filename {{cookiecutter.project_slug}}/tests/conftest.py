"""Fixtures shared by every test."""

import functools
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.notes.dependencies import get_note_service
from app.modules.notes.service import NoteService

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Serve a fresh app, with its own empty note service, to each test."""
    app = create_app()
    app.dependency_overrides[get_note_service] = functools.cache(NoteService)
    with TestClient(app) as test_client:
        yield test_client
