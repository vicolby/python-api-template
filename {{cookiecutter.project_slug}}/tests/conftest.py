"""Fixtures shared by every test."""

from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Serve a fresh app to each test."""
    with TestClient(create_app()) as test_client:
        yield test_client
