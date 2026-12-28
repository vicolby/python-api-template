"""Placing and reading orders over HTTP: a real database, stub rates."""

import uuid
from http import HTTPStatus
from types import MappingProxyType
from typing import TYPE_CHECKING

import httpx2
import pytest

from app.services.rates import ExchangeRates, get_exchange_rates

if TYPE_CHECKING:
    from fastapi import FastAPI

    from tests.modules.conftest import Shop

pytestmark = pytest.mark.docker

BOOK = MappingProxyType(
    {"sku": "book", "unit_price": "19.99", "quantity": 2},
)
ORDER_ID = "id"


def test_order_is_priced_in_dollars_and_euros(shop: Shop) -> None:
    """The answer carries the dollar prices and the converted total."""
    created = shop.place(promo_code="WELCOME10")

    assert created == {
        "id": created[ORDER_ID],
        "status": "new",
        "items": [BOOK],
        "promo_code": "WELCOME10",
        "subtotal_usd": "39.98",
        "discount_usd": "4.00",
        "tax_usd": "2.88",
        "total_usd": "38.86",
        "customer_currency": "EUR",
        "exchange_rate": "0.90000000",
        "customer_total": "34.97",
    }
    assert str(uuid.UUID(created[ORDER_ID])) == created[ORDER_ID]


def test_order_is_read_back_as_it_was_created(shop: Shop) -> None:
    """Reading an order gives what creating it answered."""
    created = shop.place()

    response = shop.read(created[ORDER_ID])

    assert response.status_code == HTTPStatus.OK
    assert response.json() == created


def test_reading_does_not_ask_the_rates_api_again(
    application: FastAPI,
    shop: Shop,
) -> None:
    """The rate is kept with the order, so a later read never calls out."""
    created = shop.place()
    no_network = httpx2.MockTransport(
        lambda request: pytest.fail(f"unexpected call to {request.url}"),
    )
    application.dependency_overrides[get_exchange_rates] = lambda: (
        ExchangeRates(
            httpx2.AsyncClient(transport=no_network),
        )
    )

    assert shop.read(created[ORDER_ID]).json() == created


def test_dollar_orders_keep_their_total(shop: Shop) -> None:
    """A customer in dollars sees the dollar total, at a rate of one."""
    created = shop.place(customer_currency="USD")

    assert created["exchange_rate"] == "1.00000000"
    assert created["customer_total"] == created["total_usd"]


def test_currency_is_accepted_in_lowercase(shop: Shop) -> None:
    """The currency is kept as the capitals the rates API quotes."""
    assert shop.place(customer_currency="jpy")["customer_currency"] == "JPY"


def test_unknown_order_answers_not_found(shop: Shop) -> None:
    """Reading an id nobody has is HTTP 404."""
    missing = uuid.uuid4()

    response = shop.read(str(missing))

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json() == {"detail": f"No order {missing}"}
