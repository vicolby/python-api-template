"""What the database connections of the service wait for, and for how long."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.db.engine import create_async_db_engine

STATEMENT_TIMEOUT_VARIABLE = "{{ cookiecutter.__env_prefix }}DATABASE_STATEMENT_TIMEOUT"

pytestmark = pytest.mark.docker


@pytest.fixture(autouse=True)
def _fresh_settings() -> None:
    """Read the settings again, with the variables of the test."""
    get_settings.cache_clear()


@pytest.mark.anyio
async def test_connections_are_told_their_timeouts(
    database_url: str,
) -> None:
    """PostgreSQL gets the statement timeout, the driver the connect one."""
    engine = create_async_db_engine(database_url)
    try:
        async with engine.connect() as connection:
            timeout = await connection.scalar(text("SHOW statement_timeout"))
            driver = await connection.get_raw_connection()
            opened = driver.driver_connection.info.get_parameters()  # type: ignore[union-attr]
    finally:
        await engine.dispose()

    assert timeout == "30s"
    assert opened["connect_timeout"] == "5"


@pytest.mark.anyio
async def test_a_slow_statement_is_cancelled(
    monkeypatch: pytest.MonkeyPatch,
    database_url: str,
) -> None:
    """PostgreSQL cancels the statement at the timeout, not when it is done."""
    monkeypatch.setenv(STATEMENT_TIMEOUT_VARIABLE, "0.2")
    get_settings.cache_clear()
    engine = create_async_db_engine(database_url)
    try:
        async with engine.connect() as connection:
            with pytest.raises(DBAPIError, match="statement timeout"):
                await connection.execute(text("SELECT pg_sleep(10)"))
    finally:
        await engine.dispose()
