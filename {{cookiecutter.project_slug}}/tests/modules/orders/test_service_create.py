"""Placing orders through the service: a real database, stub rates."""

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from app.modules.orders.exceptions import UnknownPromoCodeError
from app.modules.orders.models import Line, OrderCreated, Status
from app.services.rates import UnknownCurrencyError

if TYPE_CHECKING:
    from tests.modules.orders.conftest import Shell

pytestmark = pytest.mark.docker

LINES = (Line(sku="book", unit_price=Decimal("19.99"), quantity=2),)
EURO = "EUR"


@pytest.mark.anyio
async def test_create_prices_converts_and_stores(shell: Shell) -> None:
    """The order is priced by the domain, converted at the API's rate, kept."""
    order = (
        await shell.service.create(
            lines=LINES,
            customer_currency="eur",
            promo_code="WELCOME10",
        )
    ).unwrap()

    assert order.pricing.total == Decimal("38.86")
    assert order.exchange_rate == Decimal("0.9")
    assert order.customer_total == Decimal("34.97")


@pytest.mark.anyio
async def test_a_created_order_is_new_and_stored(shell: Shell) -> None:
    """The order starts new, with the currency in capitals, and is kept."""
    order = (
        await shell.service.create(
            lines=LINES,
            customer_currency="eur",
            promo_code=None,
        )
    ).unwrap()

    assert order.status is Status.NEW
    assert order.customer_currency == EURO
    assert (await shell.service.get(order.id)).unwrap() == order


@pytest.mark.anyio
async def test_create_announces_the_order(shell: Shell) -> None:
    """Once stored, the order is published exactly once."""
    order = (
        await shell.service.create(
            lines=LINES,
            customer_currency=EURO,
            promo_code=None,
        )
    ).unwrap()

    assert shell.published.events == [
        OrderCreated(
            order_id=order.id,
            customer_currency=EURO,
            customer_total=order.customer_total,
        ),
    ]


@pytest.mark.anyio
async def test_a_bad_promo_code_stores_nothing(shell: Shell) -> None:
    """The domain's failure comes back as the value it is."""
    outcome = await shell.service.create(
        lines=LINES,
        customer_currency=EURO,
        promo_code="FREE",
    )

    assert isinstance(outcome.failure(), UnknownPromoCodeError)
    assert shell.published.events == []


@pytest.mark.anyio
async def test_an_unknown_currency_raises(shell: Shell) -> None:
    """A failure of the rates API is an exception, and nothing is announced."""
    with pytest.raises(UnknownCurrencyError):
        await shell.service.create(
            lines=LINES,
            customer_currency="XXX",
            promo_code=None,
        )

    assert shell.published.events == []
