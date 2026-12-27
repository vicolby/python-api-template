"""Fixtures shared by every test."""

from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from loguru import logger

from app.main import create_app

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Serve a fresh app to each test."""
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def log_messages() -> Iterator[list[str]]:
    """Collect the messages logged during the test.

    Creating an app reconfigures logging and drops this collector, so a test
    that serves the app asks for ``client`` before ``log_messages``.
    """
    messages: list[str] = []
    handler_id = logger.add(messages.append, format="{message}")
    yield messages
    logger.remove(handler_id)
