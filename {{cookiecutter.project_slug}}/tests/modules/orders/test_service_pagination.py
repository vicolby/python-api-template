"""Listing orders through the service."""

from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from app.modules.orders.exceptions import InvalidCursorError
from app.modules.orders.models import Line

if TYPE_CHECKING:
    from app.modules.orders.models import Order
    from tests.modules.orders.conftest import Shell

pytestmark = pytest.mark.docker

PAIR = 2


async def place(shell: Shell) -> Order:
    """Place an order of one book, in euros."""
    return (
        await shell.service.create(
            lines=[Line(sku="book", unit_price=Decimal("20.00"), quantity=1)],
            customer_currency="EUR",
            promo_code=None,
        )
    ).unwrap()


@pytest.mark.anyio
async def test_a_page_holds_the_first_orders(shell: Shell) -> None:
    """The limit cuts the list, and the cursor says where it goes on."""
    first = await place(shell)
    second = await place(shell)
    await place(shell)

    page = (await shell.service.list_page(limit=PAIR, cursor=None)).unwrap()

    assert page.orders == (first, second)
    assert page.next_cursor is not None


@pytest.mark.anyio
async def test_the_cursor_goes_on_after_the_page(shell: Shell) -> None:
    """The next page starts with the order after the last one shown."""
    await place(shell)
    await place(shell)
    third = await place(shell)
    first_page = (
        await shell.service.list_page(limit=PAIR, cursor=None)
    ).unwrap()

    second_page = (
        await shell.service.list_page(limit=PAIR, cursor=first_page.next_cursor)
    ).unwrap()

    assert second_page.orders == (third,)
    assert second_page.next_cursor is None


@pytest.mark.anyio
async def test_a_bad_cursor_is_a_failure_value(shell: Shell) -> None:
    """The domain's refusal comes back as the value it is."""
    outcome = await shell.service.list_page(limit=PAIR, cursor="garbage")

    assert isinstance(outcome.failure(), InvalidCursorError)
