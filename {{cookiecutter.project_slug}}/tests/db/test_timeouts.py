"""What the database connections of the service wait for, and for how long."""

from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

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
