"""Placing an order twice with one Idempotency-Key, over HTTP."""

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from tests.problems import read_problem

if TYPE_CHECKING:
    from tests.modules.conftest import Shop

pytestmark = pytest.mark.docker

KEY = "checkout-7f3a"
ID = "id"
ORDERS = "orders"
KEY_LIMIT = 255
TOO_LONG = "k" * (KEY_LIMIT + 1)
LONGEST = "k" * KEY_LIMIT


def placed_orders(shop: Shop) -> list[str]:
    """Name every order of the service."""
    page = shop.page().json()
    return [order[ID] for order in page[ORDERS]]


def test_a_repeat_answers_the_same_order(shop: Shop) -> None:
    """The retry is told what the first answer was, as a created order."""
    first = shop.post(key=KEY)

    second = shop.post(key=KEY)

    assert first.status_code == HTTPStatus.CREATED
    assert second.status_code == HTTPStatus.CREATED
    assert second.json() == first.json()


def test_a_repeat_places_no_second_order(shop: Shop) -> None:
    """Only one order exists after any number of retries."""
    created = shop.place(key=KEY)

    shop.post(key=KEY)
    shop.post(key=KEY)

    assert placed_orders(shop) == [created[ID]]


def test_a_retry_may_spell_prices_differently(shop: Shop) -> None:
    """The same order with another price spelling is the same request."""
    spelled = {"sku": "book", "unit_price": "19.990", "quantity": 2}
    created = shop.place(key=KEY)

    again = shop.post(key=KEY, items=[spelled])

    assert again.status_code == HTTPStatus.CREATED
    assert again.json() == created


def test_the_retry_sees_the_order_as_it_is_now(shop: Shop) -> None:
    """The key finds its order: a later status shows in the retry."""
    created = shop.place(key=KEY)
    shop.move(created[ID], "paid")

    again = shop.post(key=KEY)

    assert again.json() == created | {"status": "paid"}


def test_a_key_with_another_request_is_refused(shop: Shop) -> None:
    """A key cannot place a second, different order."""
    created = shop.place(key=KEY)

    response = shop.post(key=KEY, customer_currency="JPY")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert read_problem(response) == {
        "type": "about:blank",
        "title": "Unprocessable Content",
        "status": HTTPStatus.UNPROCESSABLE_CONTENT,
        "detail": "The Idempotency-Key was used with a different request.",
    }
    assert placed_orders(shop) == [created[ID]]


def test_different_keys_place_different_orders(shop: Shop) -> None:
    """Two keys never share an order, even for the same request."""
    first = shop.place(key=KEY)
    second = shop.place(key="another")

    assert first[ID] != second[ID]
    assert placed_orders(shop) == [first[ID], second[ID]]


def test_requests_without_a_key_are_all_placed(shop: Shop) -> None:
    """The key is optional: without it, every request is a new order."""
    first = shop.place()
    second = shop.place()

    assert first[ID] != second[ID]


def test_a_failed_request_does_not_use_its_key(shop: Shop) -> None:
    """Only a placed order keeps its key, so the fixed request may reuse it."""
    refused = shop.post(key=KEY, promo_code="NOPE")
    fixed = shop.post(key=KEY)

    assert refused.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert fixed.status_code == HTTPStatus.CREATED


@pytest.mark.parametrize("key", ["", TOO_LONG, "with space", "tab\there"])
def test_a_key_out_of_bounds_is_refused(
    shop: Shop,
    key: str,
) -> None:
    """An empty, long or spaced key, or one with a control character, fails."""
    response = shop.post(key=key)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert [found["loc"] for found in response.json()["errors"]] == [
        ["header", "idempotency-key"],
    ]
    assert placed_orders(shop) == []


def test_the_longest_key_is_accepted(shop: Shop) -> None:
    """A key of 255 characters, the most the table keeps, places an order."""
    assert shop.post(key=LONGEST).status_code == HTTPStatus.CREATED
