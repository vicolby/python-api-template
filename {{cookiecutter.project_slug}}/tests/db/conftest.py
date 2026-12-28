"""Fixtures for the database tests."""

from typing import TYPE_CHECKING

import pytest

from tests.postgres import alembic_config_for

if TYPE_CHECKING:
    from alembic.config import Config


@pytest.fixture
def alembic_config(database_url: str) -> Config:
    """Configure Alembic on the test's own empty database."""
    return alembic_config_for(database_url)
