"""Placing orders with an idempotency key through the service."""

from decimal import Decimal
from typing import TYPE_CHECKING

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.exceptions import IdempotencyKeyReusedError
from app.modules.orders.models import Line, OrderCreated
from app.services.rates import ExchangeRates
from tests.modules.orders.conftest import Published, build_service

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

    from app.modules.orders.models import Order
    from tests.modules.orders.conftest import Shell

pytestmark = pytest.mark.docker

LINES = (Line(sku="book", unit_price=Decimal("19.99"), quantity=2),)
OTHER_LINES = (Line(sku="pen", unit_price=Decimal("1.50"), quantity=1),)
KEY = "checkout-7f3a"
EURO = "EUR"


async def place(
    shell: Shell,
    key: str | None,
    lines: tuple[Line, ...] = LINES,
) -> Order:
    """Place the order of the lines with the key, expecting it to succeed."""
    return (
        await shell.service.create(
            lines=lines,
            customer_currency=EURO,
            promo_code=None,
            idempotency_key=key,
        )
    ).unwrap()


def silent_rates() -> ExchangeRates:
    """Give a rates client that fails the test if it is ever asked."""
    return ExchangeRates(
        httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: pytest.fail(
                    f"unexpected call to {request.url}"
                ),
            ),
        ),
    )


@pytest.mark.anyio
async def test_a_retry_gives_the_same_order(shell: Shell) -> None:
    """The retry gets the order the key placed."""
    first = await place(shell, KEY)

    assert await place(shell, KEY) == first


@pytest.mark.anyio
async def test_a_retry_announces_nothing(shell: Shell) -> None:
    """The order was announced once, when it was placed."""
    first = await place(shell, KEY)
    await place(shell, KEY)

    assert shell.published.events == [
        OrderCreated(
            order_id=first.id,
            customer_currency=EURO,
            customer_total=first.customer_total,
        ),
    ]


@pytest.mark.anyio
async def test_a_retry_does_not_ask_the_rates_api(
    shell: Shell,
    engine: AsyncEngine,
) -> None:
    """The rate is kept with the order, so a retry never calls out."""
    first = await place(shell, KEY)

    async with AsyncSession(engine) as session:
        service = build_service(session, silent_rates(), Published())
        retried = await service.create(
            lines=LINES,
            customer_currency=EURO,
            promo_code=None,
            idempotency_key=KEY,
        )

    assert retried.unwrap() == first


@pytest.mark.anyio
async def test_a_key_with_another_request_fails(shell: Shell) -> None:
    """The key stays with the request that used it first."""
    first = await place(shell, KEY)

    outcome = await shell.service.create(
        lines=OTHER_LINES,
        customer_currency=EURO,
        promo_code=None,
        idempotency_key=KEY,
    )

    stored = await shell.service.list_page(limit=10, cursor=None)
    assert isinstance(outcome.failure(), IdempotencyKeyReusedError)
    assert stored.unwrap().orders == (first,)


@pytest.mark.anyio
async def test_each_key_places_its_own_order(shell: Shell) -> None:
    """A key never answers an order another key placed."""
    first = await place(shell, KEY)
    second = await place(shell, "another")

    assert first.id != second.id


@pytest.mark.anyio
async def test_no_key_never_replays(shell: Shell) -> None:
    """Without a key, the same request places an order each time."""
    first = await place(shell, None)
    second = await place(shell, None)

    assert first.id != second.id
