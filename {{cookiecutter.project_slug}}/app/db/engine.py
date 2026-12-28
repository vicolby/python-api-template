"""The engines, and the session each request works with."""

import functools
from typing import TYPE_CHECKING, Annotated, Final

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from sqlalchemy import Engine

MILLISECONDS: Final = 1000


def create_db_engine(url: str) -> Engine:
    """Build a synchronous engine, for Alembic and for tests' setup code."""
    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


def create_async_db_engine(url: str) -> AsyncEngine:
    """Build the engine the service works with, from the pool settings.

    Connections are checked on use and replaced when old. A connection that
    cannot be opened fails after a few seconds, and PostgreSQL cancels any
    statement that runs longer than the statement timeout.
    """
    settings = get_settings()
    statement_timeout = round(
        settings.database_statement_timeout * MILLISECONDS
    )
    return create_async_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout,
        pool_recycle=settings.database_pool_recycle,
        connect_args={
            "connect_timeout": settings.database_connect_timeout,
            "options": f"-c statement_timeout={statement_timeout}",
        },
    )


@functools.cache
def get_engine() -> AsyncEngine:
    """Return the engine for the configured database, built once."""
    return create_async_db_engine(
        get_settings().database_url.get_secret_value()
    )


@functools.cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the factory of sessions on the configured engine."""
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession]:
    """Give a request its own session, closed when the request is done.

    Use it as a FastAPI dependency and pass the session to the repositories
    that need it, rather than opening sessions inside them. Nothing is
    committed for you: commit in the code that owns the transaction.
    """
    async with get_session_factory()() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
"""The session, as a route parameter: ``session: SessionDep``."""


async def dispose_engine() -> None:
    """Close the pooled connections, when the application shuts down."""
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
    get_session_factory.cache_clear()
    get_engine.cache_clear()
