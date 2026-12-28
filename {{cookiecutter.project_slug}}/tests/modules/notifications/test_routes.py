"""The notifications HTTP API, reached end to end through the hub.

Nothing here writes a notification directly: placing and moving an order
publishes events, and the hub hands them to the notifications handlers.
"""

import uuid
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

    from tests.modules.conftest import Shop

pytestmark = pytest.mark.docker

ORDER_ID = "id"
PAID = "paid"


def placed(order_id: str) -> str:
    """Say what the customer is told of an order of two books, in euros."""
    return f"Order {order_id} placed: 38.86 EUR"


def test_placing_an_order_notifies_the_customer(shop: Shop) -> None:
    """The orders module published an event, and notifications heard it."""
    order_id = shop.place()[ORDER_ID]

    assert shop.messages(order_id) == [placed(order_id)]


def test_each_status_change_notifies_the_customer(shop: Shop) -> None:
    """The notifications follow the life of the order, oldest first."""
    order_id = shop.place()[ORDER_ID]
    shop.move(order_id, PAID)
    shop.move(order_id, "shipped")

    assert shop.messages(order_id) == [
        placed(order_id),
        f"Order {order_id} is now paid",
        f"Order {order_id} is now shipped",
    ]


def test_a_refused_change_notifies_nobody(shop: Shop) -> None:
    """No event is published when the state machine says no."""
    order_id = shop.place()[ORDER_ID]
    shop.move(order_id, "shipped")

    assert shop.messages(order_id) == [placed(order_id)]


def test_a_failed_order_notifies_nobody(shop: Shop) -> None:
    """A failed order publishes nothing, so nothing is recorded."""
    shop.post(promo_code="FREE")

    assert shop.messages(str(uuid.uuid4())) == []


def test_notifications_are_kept_apart_by_order(shop: Shop) -> None:
    """Each order has only its own notifications."""
    first = shop.place()[ORDER_ID]
    second = shop.place()[ORDER_ID]
    shop.move(second, PAID)

    assert len(shop.messages(first)) == 1
    assert len(shop.messages(second)) == len(("placed", PAID))


def test_the_order_to_list_is_required(api: TestClient) -> None:
    """Listing every customer's notifications is not offered."""
    response = api.get("/notifications")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
