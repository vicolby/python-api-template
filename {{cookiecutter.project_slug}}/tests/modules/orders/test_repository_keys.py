"""The idempotency keys table, on a real PostgreSQL migrated to the head."""

import dataclasses
import uuid
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.models import Order, Placed
from app.modules.orders.repository import IdempotencyKeys, OrderRepository
from tests.modules.orders.test_repository import ORDER

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.docker

KEY = "key-1"
FINGERPRINT = "print"
OTHER = dataclasses.replace(ORDER, id=uuid.UUID(int=2))


async def stored(engine: AsyncEngine, *orders: Order) -> None:
    """Commit the orders, in one session."""
    async with AsyncSession(engine) as writing:
        repository = OrderRepository(writing)
        for order in orders:
            repository.add(order)
        await repository.commit()


async def keyed(engine: AsyncEngine, key: str) -> Placed | None:
    """Find what the key placed, in a session of its own."""
    async with AsyncSession(engine) as reading:
        return await IdempotencyKeys(reading).get(key)


@pytest.mark.anyio
async def test_a_key_is_read_back_with_its_order(engine: AsyncEngine) -> None:
    """The key gives the order it was written with, and its fingerprint."""
    async with AsyncSession(engine) as writing:
        repository = OrderRepository(writing)
        repository.add(ORDER)
        IdempotencyKeys(writing).add(KEY, ORDER.id, FINGERPRINT)
        await repository.commit()

    assert await keyed(engine, KEY) == Placed(
        order=ORDER,
        fingerprint=FINGERPRINT,
    )


@pytest.mark.anyio
async def test_an_unknown_key_is_none(engine: AsyncEngine) -> None:
    """A key nobody used finds nothing."""
    assert await keyed(engine, "unknown") is None


@pytest.mark.anyio
async def test_a_key_is_unique(engine: AsyncEngine) -> None:
    """The table, not only the service, refuses a key used twice."""
    await stored(engine, ORDER, OTHER)
    async with AsyncSession(engine) as writing:
        repository = OrderRepository(writing)
        keys = IdempotencyKeys(writing)
        keys.add(KEY, ORDER.id, FINGERPRINT)
        await repository.commit()
        keys.add(KEY, OTHER.id, FINGERPRINT)
        with pytest.raises(IntegrityError, match="uq_order_idempotency"):
            await repository.commit()


@pytest.mark.anyio
async def test_a_key_waits_for_the_commit(engine: AsyncEngine) -> None:
    """Like the order it belongs to, a key is lost without a commit."""
    await stored(engine, ORDER)
    async with AsyncSession(engine) as writing:
        IdempotencyKeys(writing).add(KEY, ORDER.id, FINGERPRINT)

    assert await keyed(engine, KEY) is None
