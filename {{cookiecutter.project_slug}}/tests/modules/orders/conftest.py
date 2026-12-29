"""Fixtures for the orders tests: a service on a real database."""

import dataclasses
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.engine import create_async_db_engine
from app.modules.orders.repository import IdempotencyKeys, OrderRepository
from app.modules.orders.service import OrderService

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from sqlalchemy.ext.asyncio import AsyncEngine

    from app.core.events import Event
    from app.services.rates import ExchangeRates


@dataclasses.dataclass
class Published:
    """The events a service published, in order."""

    events: list[Event] = dataclasses.field(default_factory=list)

    async def __call__(self, event: Event) -> None:
        """Remember the event, as the hub's ``publish`` would pass it on."""
        self.events.append(event)


@dataclasses.dataclass(frozen=True)
class Shell:
    """A service and the events it published."""

    service: OrderService
    published: Published


def build_service(
    session: AsyncSession,
    rates: ExchangeRates,
    published: Published,
) -> OrderService:
    """Build a service on the session, announcing to ``published``."""
    return OrderService(
        repository=OrderRepository(session),
        keys=IdempotencyKeys(session),
        rates=rates,
        publish=published,
    )


@pytest.fixture
async def engine(migrated_database_url: str) -> AsyncIterator[AsyncEngine]:
    """Give an engine on the test's own migrated database."""
    test_engine = create_async_db_engine(migrated_database_url)
    yield test_engine
    await test_engine.dispose()


@pytest.fixture
async def shell(
    engine: AsyncEngine,
    stub_rates: ExchangeRates,
) -> AsyncIterator[Shell]:
    """Build a service on a session, with the stubbed rates API."""
    published = Published()
    async with AsyncSession(engine) as session:
        yield Shell(build_service(session, stub_rates, published), published)
