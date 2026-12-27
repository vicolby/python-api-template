"""The engine and the session each request works with."""

import functools
from typing import TYPE_CHECKING

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings

if TYPE_CHECKING:
    from collections.abc import Generator
    from sqlite3 import Connection

    from sqlalchemy import Engine
    from sqlalchemy.pool import ConnectionPoolEntry

IN_MEMORY_SQLITE = frozenset((None, "", ":memory:"))


def enable_foreign_keys(
    connection: Connection,
    _record: ConnectionPoolEntry,
) -> None:
    """Enforce SQLite foreign keys before the connection is used."""
    autocommit = connection.autocommit
    connection.autocommit = True
    try:
        connection.execute("PRAGMA foreign_keys=ON").close()
    finally:
        connection.autocommit = autocommit


def create_db_engine(url: str) -> Engine:
    """Build an engine for the database URL.

    An in-memory SQLite database lives in one connection, so that connection
    is shared by every thread, as FastAPI runs sync routes in a thread pool.
    """
    parsed = make_url(url)
    if (
        parsed.get_backend_name() == "sqlite"
        and parsed.database in IN_MEMORY_SQLITE
    ):
        engine = create_engine(
            url,
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
    else:
        engine = create_engine(url, pool_pre_ping=True)
    if parsed.get_backend_name() == "sqlite":
        event.listen(engine, "connect", enable_foreign_keys)
    return engine


@functools.cache
def get_engine() -> Engine:
    """Return the engine for the configured database, built once."""
    return create_db_engine(get_settings().database_url.get_secret_value())


@functools.cache
def get_session_factory() -> sessionmaker[Session]:
    """Return the factory of sessions on the configured engine."""
    return sessionmaker(get_engine(), expire_on_commit=False)


def get_session() -> Generator[Session]:
    """Give a request its own session, closed when the request is done.

    Use it as a FastAPI dependency and pass the session to the services that
    need it, rather than opening sessions inside them. Nothing is committed
    for you: commit in the code that owns the transaction.
    """
    with get_session_factory()() as session:
        yield session
