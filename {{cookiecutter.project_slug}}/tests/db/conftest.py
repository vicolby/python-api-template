"""Fixtures for the database tests."""

from typing import TYPE_CHECKING

import pytest

from app.core.config import get_settings
from app.db.engine import create_async_db_engine
from tests.postgres import alembic_config_for

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from alembic.config import Config
    from sqlalchemy.ext.asyncio import AsyncEngine

DATABASE_PREFIX = "{{ cookiecutter.__env_prefix }}DATABASE_"


@pytest.fixture
def alembic_config(database_url: str) -> Config:
    """Configure Alembic on the test's own empty database."""
    return alembic_config_for(database_url)


@pytest.fixture
async def service_engine(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
) -> AsyncIterator[AsyncEngine]:
    """Build the service's engine on the test's own database, and dispose it.

    Parametrize it indirectly with the database variables to set, without
    their prefix: ``{"POOL_SIZE": "1"}``.
    """
    variables: dict[str, str] = getattr(request, "param", {})
    for name, setting in variables.items():
        monkeypatch.setenv(f"{DATABASE_PREFIX}{name}", setting)
    get_settings.cache_clear()
    engine = create_async_db_engine(database_url)
    yield engine
    await engine.dispose()
    get_settings.cache_clear()
