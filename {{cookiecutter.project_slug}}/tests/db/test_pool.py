"""The pool of the engine the service works with, from the settings."""

import asyncio
import time
from typing import TYPE_CHECKING

import anyio
import pytest
from sqlalchemy import text
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.pool import QueuePool

from app.db.engine import create_db_engine

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

ENGINE = "service_engine"
POOL_TIMEOUT = 0.2
PAST_RECYCLE = 1.5
BACKEND = text("SELECT pg_backend_pid()")
TERMINATE = text("SELECT pg_terminate_backend(:pid, 5000)")

pytestmark = pytest.mark.docker


async def backend_of(engine: AsyncEngine) -> int:
    """Check out a connection, and give the server process behind it."""
    async with engine.connect() as connection:
        pid: int = await connection.scalar(BACKEND)
    return pid


@pytest.mark.anyio
@pytest.mark.parametrize(
    (ENGINE, "size", "waits"),
    [
        ({}, 5, 10.0),
        ({"POOL_SIZE": "3", "POOL_TIMEOUT": "1.5"}, 3, 1.5),
    ],
    indirect=[ENGINE],
)
async def test_the_pool_follows_the_settings(
    service_engine: AsyncEngine,
    size: int,
    waits: float,
) -> None:
    """The engine keeps a queue of connections, sized and timed as set."""
    pool = service_engine.pool

    assert isinstance(pool, QueuePool)
    assert pool.size() == size
    assert pool.timeout() == waits


@pytest.mark.anyio
@pytest.mark.parametrize(
    (ENGINE, "connections"),
    [
        ({"POOL_TIMEOUT": "0.2"}, 15),
        ({"POOL_TIMEOUT": "0.2", "POOL_SIZE": "1", "MAX_OVERFLOW": "1"}, 2),
    ],
    indirect=[ENGINE],
)
async def test_a_full_pool_waits_then_fails(
    service_engine: AsyncEngine,
    connections: int,
) -> None:
    """The pool opens its size and overflow, then waits the pool timeout."""
    held = [service_engine.connect() for _ in range(connections)]
    await asyncio.gather(*(connection.start() for connection in held))

    started = time.perf_counter()
    with pytest.raises(PoolTimeoutError):
        await backend_of(service_engine)
    waited = time.perf_counter() - started

    await asyncio.gather(*(connection.close() for connection in held))
    assert waited >= POOL_TIMEOUT


@pytest.mark.anyio
@pytest.mark.parametrize(
    ENGINE,
    [{"POOL_RECYCLE": "1"}],
    indirect=True,
)
async def test_an_old_connection_is_replaced(
    service_engine: AsyncEngine,
) -> None:
    """A connection is reused until the pool recycle, then opened anew."""
    first = await backend_of(service_engine)
    reused = await backend_of(service_engine)
    await anyio.sleep(PAST_RECYCLE)
    renewed = await backend_of(service_engine)

    assert reused == first
    assert renewed != first


@pytest.mark.anyio
async def test_a_dropped_connection_is_replaced(
    service_engine: AsyncEngine,
    database_url: str,
) -> None:
    """A connection the server closed is checked before use, and replaced."""
    dropped = await backend_of(service_engine)
    other = create_db_engine(database_url)
    with other.connect() as connection:
        connection.execute(TERMINATE, {"pid": dropped})
    other.dispose()

    assert await backend_of(service_engine) != dropped
