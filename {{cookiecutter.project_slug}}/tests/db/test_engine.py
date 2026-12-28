"""The engine and the request-scoped session."""

from typing import TYPE_CHECKING

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.engine import (
    create_db_engine,
    dispose_engine,
    get_engine,
    get_session,
)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy import Engine

TABLES = text(
    "SELECT table_name FROM information_schema.tables "
    "WHERE table_schema = 'public'",
)
INVALID_INSERT = text("INSERT INTO note (id) VALUES (:value)")
HIDDEN_PARAMETERS = "SQL parameters hidden due to hide_parameters=True"

pytestmark = pytest.mark.docker


@pytest.fixture
def sync_engine(database_url: str) -> Iterator[Engine]:
    """Build a synchronous engine on the test database, and dispose it."""
    engine = create_db_engine(database_url)
    yield engine
    engine.dispose()


def test_data_survives_new_engines(database_url: str) -> None:
    """A table made through one engine is seen through another."""
    first: Engine = create_db_engine(database_url)
    with first.begin() as connection:
        connection.execute(text("CREATE TABLE note (id INTEGER)"))
    first.dispose()

    second = create_db_engine(database_url)
    with second.connect() as connection:
        assert list(connection.execute(TABLES).scalars()) == ["note"]
    second.dispose()


def test_engine_is_built_once_from_the_settings(
    configured_database: str,
) -> None:
    """The configured URL decides the engine, and it is reused."""
    assert get_engine() is get_engine()
    assert get_engine().url.database == configured_database.rsplit("/", 1)[1]


@pytest.mark.anyio
@pytest.mark.usefixtures("configured_database")
async def test_each_request_gets_its_own_closed_session() -> None:
    """A session works inside the request and is closed after it."""
    requests = get_session()
    session = await anext(requests)

    assert (await session.execute(text("SELECT 1"))).scalar_one() == 1
    assert session.in_transaction()
    await requests.aclose()
    assert not session.in_transaction()
    await dispose_engine()


@pytest.mark.anyio
@pytest.mark.usefixtures("configured_database")
async def test_disposing_builds_a_new_engine_next() -> None:
    """Shutdown closes the pool, and a later start builds an engine again."""
    engine = get_engine()
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))

    await dispose_engine()

    assert get_engine() is not engine
    await dispose_engine()


def test_sync_errors_hide_bound_parameters(sync_engine: Engine) -> None:
    """The synchronous engine omits parameter reprs from failed inserts."""
    with sync_engine.begin() as connection:
        connection.execute(text("CREATE TABLE note (id INTEGER)"))
        with pytest.raises(DBAPIError, match=HIDDEN_PARAMETERS):
            connection.execute(INVALID_INSERT, {"value": "private-value"})


@pytest.mark.anyio
@pytest.mark.usefixtures("configured_database")
async def test_async_errors_hide_bound_parameters() -> None:
    """The request engine omits parameter reprs from failed inserts."""
    try:
        async with get_engine().begin() as connection:
            await connection.execute(text("CREATE TABLE note (id INTEGER)"))
            with pytest.raises(DBAPIError, match=HIDDEN_PARAMETERS):
                await connection.execute(
                    INVALID_INSERT,
                    {"value": "private-value"},
                )
    finally:
        await dispose_engine()
