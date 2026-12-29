"""What the database connections of the service wait for, and for how long."""

from typing import TYPE_CHECKING

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.db.engine import create_async_db_engine

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.docker


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("service_engine", "statement", "connect"),
    [
        ({}, "30s", "5"),
        ({"STATEMENT_TIMEOUT": "0.25", "CONNECT_TIMEOUT": "2"}, "250ms", "2"),
    ],
    indirect=["service_engine"],
)
async def test_connections_are_told_their_timeouts(
    service_engine: AsyncEngine,
    statement: str,
    connect: str,
) -> None:
    """PostgreSQL gets the statement timeout, the driver the connect one."""
    async with service_engine.connect() as connection:
        timeout = await connection.scalar(text("SHOW statement_timeout"))
        driver = await connection.get_raw_connection()
        opened = driver.driver_connection.info.get_parameters()  # type: ignore[union-attr]

    assert timeout == statement
    assert opened["connect_timeout"] == connect


@pytest.mark.anyio
@pytest.mark.parametrize(
    "service_engine",
    [{"STATEMENT_TIMEOUT": "0.2"}],
    indirect=True,
)
async def test_a_slow_statement_is_cancelled(
    service_engine: AsyncEngine,
) -> None:
    """PostgreSQL cancels the statement at the timeout, not when it is done."""
    async with service_engine.connect() as connection:
        with pytest.raises(DBAPIError, match="statement timeout"):
            await connection.execute(text("SELECT pg_sleep(10)"))


@pytest.mark.anyio
async def test_the_options_of_the_url_are_kept(database_url: str) -> None:
    """A search path set in the URL applies, next to the statement timeout."""
    url = make_url(database_url).update_query_dict(
        {"options": "-c search_path=app"},
    )
    get_settings.cache_clear()
    engine = create_async_db_engine(url.render_as_string(hide_password=False))
    async with engine.connect() as connection:
        path = await connection.scalar(text("SHOW search_path"))
        timeout = await connection.scalar(text("SHOW statement_timeout"))
    await engine.dispose()

    assert (path, timeout) == ("app", "30s")
