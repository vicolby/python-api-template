"""The orders repository, on a real PostgreSQL migrated to the head."""

import dataclasses
import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.models import Line, Order, Pricing, Status
from app.modules.orders.repository import OrderRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.docker

ORDER = Order(
    id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
    lines=(
        Line(sku="book", unit_price=Decimal("19.99"), quantity=2),
        Line(sku="pen", unit_price=Decimal("5.00"), quantity=1),
    ),
    promo_code="WELCOME10",
    status=Status.NEW,
    pricing=Pricing(
        subtotal=Decimal("44.98"),
        discount=Decimal("4.50"),
        tax=Decimal("3.24"),
        total=Decimal("43.72"),
    ),
    customer_currency="EUR",
    exchange_rate=Decimal("0.93502000"),
    customer_total=Decimal("40.88"),
)


async def stored(engine: AsyncEngine, order: Order) -> None:
    """Commit an order, in a session of its own."""
    async with AsyncSession(engine) as writing:
        repository = OrderRepository(writing)
        repository.add(order)
        await repository.commit()


async def read(engine: AsyncEngine, order_id: uuid.UUID) -> Order | None:
    """Read an order, in a session of its own."""
    async with AsyncSession(engine) as reading:
        return await OrderRepository(reading).get(order_id)


@pytest.mark.anyio
async def test_an_added_order_is_read_back_whole(engine: AsyncEngine) -> None:
    """Every field of an order survives the table, in a new session."""
    await stored(engine, ORDER)

    assert await read(engine, ORDER.id) == ORDER


@pytest.mark.anyio
async def test_an_unknown_order_is_none(engine: AsyncEngine) -> None:
    """Asking for an id nobody has gives nothing."""
    assert await read(engine, uuid.uuid4()) is None


@pytest.mark.anyio
async def test_a_new_status_is_kept_once_committed(
    engine: AsyncEngine,
) -> None:
    """The status changes, and nothing else about the order does."""
    await stored(engine, ORDER)
    async with AsyncSession(engine) as writing:
        repository = OrderRepository(writing)
        await repository.set_status(ORDER.id, Status.PAID)
        await repository.commit()

    assert await read(engine, ORDER.id) == dataclasses.replace(
        ORDER,
        status=Status.PAID,
    )


@pytest.mark.anyio
async def test_a_status_not_committed_is_lost(engine: AsyncEngine) -> None:
    """The caller owns the transaction: nothing is kept until it commits."""
    await stored(engine, ORDER)
    async with AsyncSession(engine) as writing:
        await OrderRepository(writing).set_status(ORDER.id, Status.PAID)

    assert await read(engine, ORDER.id) == ORDER
