"""Reading orders and moving their statuses through the service."""

import dataclasses
import uuid
from decimal import Decimal
from typing import TYPE_CHECKING

import pytest

from app.modules.orders.exceptions import (
    InvalidTransitionError,
    OrderNotFoundError,
)
from app.modules.orders.models import Line, Order, OrderStatusChanged, Status

if TYPE_CHECKING:
    from tests.modules.orders.conftest import Shell

pytestmark = pytest.mark.docker


async def placed(shell: Shell) -> Order:
    """Place an order of one book, in euros."""
    return (
        await shell.service.create(
            lines=[Line(sku="book", unit_price=Decimal("20.00"), quantity=1)],
            customer_currency="EUR",
            promo_code=None,
        )
    ).unwrap()


@pytest.mark.anyio
async def test_get_of_an_unknown_order_fails(shell: Shell) -> None:
    """Nobody has the id, so the answer is a not-found value."""
    outcome = await shell.service.get(uuid.uuid4())

    assert isinstance(outcome.failure(), OrderNotFoundError)


@pytest.mark.anyio
async def test_a_move_is_stored_and_announced(shell: Shell) -> None:
    """The new status is kept, and announced with the one it replaced."""
    order = await placed(shell)

    moved = (await shell.service.change_status(order.id, Status.PAID)).unwrap()

    assert moved == dataclasses.replace(order, status=Status.PAID)
    assert (await shell.service.get(order.id)).unwrap() == moved
    assert shell.published.events[-1] == OrderStatusChanged(
        order_id=order.id,
        previous_status=Status.NEW,
        status=Status.PAID,
    )


@pytest.mark.anyio
async def test_a_refused_move_changes_nothing(shell: Shell) -> None:
    """The state machine says no, so the order stays as it was."""
    order = await placed(shell)

    outcome = await shell.service.change_status(order.id, Status.SHIPPED)

    assert isinstance(outcome.failure(), InvalidTransitionError)
    assert (await shell.service.get(order.id)).unwrap().status is Status.NEW
    assert len(shell.published.events) == 1


@pytest.mark.anyio
async def test_moving_an_unknown_order_fails(shell: Shell) -> None:
    """There is nothing to move, and nothing is announced."""
    outcome = await shell.service.change_status(uuid.uuid4(), Status.PAID)

    assert isinstance(outcome.failure(), OrderNotFoundError)
    assert shell.published.events == []
