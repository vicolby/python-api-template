"""Requests that use one idempotency key at the same time."""

import asyncio
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.models import Line
from app.modules.orders.repository import OrderRepository
from tests.modules.orders.conftest import Published, build_service

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

    from app.modules.orders.models import Order
    from app.services.rates import ExchangeRates

pytestmark = pytest.mark.docker

LINES = (Line(sku="book", unit_price=Decimal("19.99"), quantity=2),)
KEY = "checkout-7f3a"
CALLERS = 5


async def call(
    engine: AsyncEngine,
    rates: ExchangeRates,
    published: Published,
) -> Order:
    """Place the order with the key, in a session and a service of its own."""
    async with AsyncSession(engine) as session:
        service = build_service(session, rates, published)
        return (
            await service.create(
                lines=LINES,
                customer_currency="EUR",
                promo_code=None,
                idempotency_key=KEY,
            )
        ).unwrap()


@pytest.mark.anyio
async def test_a_race_places_one_order(
    engine: AsyncEngine,
    stub_rates: ExchangeRates,
) -> None:
    """Callers that race with one key all get the order one of them placed."""
    announced = [Published() for _ in range(CALLERS)]

    orders = await asyncio.gather(
        *(call(engine, stub_rates, published) for published in announced),
    )

    async with AsyncSession(engine) as session:
        stored = await OrderRepository(session).list_after(None, CALLERS + 1)
    assert set(orders) == {orders[0]}
    assert stored == [orders[0]]
    assert sum(len(published.events) for published in announced) == 1
