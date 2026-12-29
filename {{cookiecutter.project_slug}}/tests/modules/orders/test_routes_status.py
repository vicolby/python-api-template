"""Moving an order through its life over HTTP."""

import uuid
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from tests.problems import PROBLEM, problem

if TYPE_CHECKING:
    from tests.modules.conftest import Shop

pytestmark = pytest.mark.docker

ORDER_ID = "id"
STATUS = "status"
PAID = "paid"
SHIPPED = "shipped"


def test_order_moves_through_its_life(shop: Shop) -> None:
    """New, paid, shipped: each answer shows the status it moved to."""
    order_id = shop.place()[ORDER_ID]

    answers = [shop.move(order_id, status) for status in (PAID, SHIPPED)]

    assert [answer.json()[STATUS] for answer in answers] == [PAID, SHIPPED]
    assert shop.read(order_id).json()[STATUS] == SHIPPED


def test_shipped_order_cannot_go_back_to_new(shop: Shop) -> None:
    """The refusal is HTTP 409, and the order stays shipped."""
    order_id = shop.place()[ORDER_ID]
    shop.move(order_id, PAID)
    shop.move(order_id, SHIPPED)

    response = shop.move(order_id, "new")

    assert response.status_code == HTTPStatus.CONFLICT
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == problem(
        HTTPStatus.CONFLICT,
        "An order cannot go from shipped to new",
    )
    assert shop.read(order_id).json()[STATUS] == SHIPPED


def test_nothing_leaves_cancelled(shop: Shop) -> None:
    """A cancelled order stays cancelled, whatever is asked."""
    order_id = shop.place()[ORDER_ID]
    shop.move(order_id, "cancelled")

    answers = [
        shop.move(order_id, status)
        for status in ("new", PAID, SHIPPED, "cancelled")
    ]

    assert {answer.status_code for answer in answers} == {HTTPStatus.CONFLICT}


def test_moving_a_missing_order_answers_not_found(shop: Shop) -> None:
    """There is no order to move, so the answer is HTTP 404."""
    response = shop.move(str(uuid.uuid4()), PAID)

    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.parametrize("status", ["", "lost", "NEW"])
def test_unknown_status_answers_unprocessable(
    shop: Shop,
    status: str,
) -> None:
    """Only the four statuses can be asked for."""
    order_id = shop.place()[ORDER_ID]

    response = shop.move(order_id, status)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
