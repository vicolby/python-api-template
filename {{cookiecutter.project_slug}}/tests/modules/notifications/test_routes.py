"""Order requests reach notification handlers through the hub."""

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from app.hub import MessageHub
from app.modules.notifications.handlers import (
    handle_order_created,
    handle_order_status_changed,
)
from app.modules.orders.models import OrderCreated, OrderStatusChanged

if TYPE_CHECKING:
    from app.core.events import Event
    from tests.modules.conftest import Shop

pytestmark = pytest.mark.docker

ORDER_ID = "id"
PAID = "paid"


async def fail_delivery(_event: Event) -> None:
    """Represent a subscriber whose reaction fails."""
    raise RuntimeError


def test_placing_an_order_notifies_the_customer(
    shop: Shop,
    log_messages: list[str],
) -> None:
    """An order request publishes the event the notification handler logs."""
    order_id = shop.place()[ORDER_ID]

    assert f"Order {order_id} placed: 38.86 EUR\n" in log_messages


def test_each_status_change_notifies_the_customer(
    shop: Shop,
    log_messages: list[str],
) -> None:
    """Requests log the order's lifecycle in the order it happened."""
    order_id = shop.place()[ORDER_ID]
    shop.move(order_id, PAID)
    shop.move(order_id, "shipped")

    assert [
        message for message in log_messages if message.startswith("Order ")
    ] == [
        f"Order {order_id} placed: 38.86 EUR\n",
        f"Order {order_id} is now paid\n",
        f"Order {order_id} is now shipped\n",
    ]


def test_a_refused_change_notifies_nobody(
    shop: Shop,
    log_messages: list[str],
) -> None:
    """The state machine's refusal publishes no status event."""
    order_id = shop.place()[ORDER_ID]
    shop.move(order_id, "shipped")

    assert [
        message for message in log_messages if message.startswith("Order ")
    ] == [
        f"Order {order_id} placed: 38.86 EUR\n",
    ]


def test_a_failed_order_notifies_nobody(
    shop: Shop,
    log_messages: list[str],
) -> None:
    """A rejected order publishes nothing for notifications to log."""
    shop.post(promo_code="FREE")

    assert not any(message.startswith("Order ") for message in log_messages)


def test_failure_preserves_a_created_order(
    shop: Shop,
    monkeypatch: pytest.MonkeyPatch,
    log_messages: list[str],
) -> None:
    """A failed reaction preserves HTTP 201, stored data and later delivery."""
    monkeypatch.setattr(
        MessageHub,
        "handlers",
        dict(MessageHub.handlers)
        | {OrderCreated: (fail_delivery, handle_order_created)},
    )

    created = shop.place()

    assert shop.read(created[ORDER_ID]).json() == created
    assert f"Order {created[ORDER_ID]} placed: 38.86 EUR\n" in log_messages
    assert any(
        "fail_delivery" in message and "OrderCreated" in message
        for message in log_messages
    )


def test_failure_preserves_a_status_change(
    shop: Shop,
    monkeypatch: pytest.MonkeyPatch,
    log_messages: list[str],
) -> None:
    """A failed reaction preserves HTTP 200, the new status and delivery."""
    order_id = shop.place()[ORDER_ID]
    monkeypatch.setattr(
        MessageHub,
        "handlers",
        dict(MessageHub.handlers)
        | {OrderStatusChanged: (fail_delivery, handle_order_status_changed)},
    )

    response = shop.move(order_id, PAID)

    assert response.status_code == HTTPStatus.OK
    assert shop.read(order_id).json()["status"] == PAID
    assert f"Order {order_id} is now paid\n" in log_messages
    assert any(
        "fail_delivery" in message and "OrderStatusChanged" in message
        for message in log_messages
    )
