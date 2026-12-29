"""Listing orders over HTTP: pages, cursors and their limits."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import pytest

from app.modules.orders.domain import DEFAULT_LIMIT, MAX_LIMIT
from tests.problems import PROBLEM

if TYPE_CHECKING:
    from tests.modules.conftest import Shop

pytestmark = pytest.mark.docker

ORDERS = "orders"
NEXT_CURSOR = "next_cursor"
LIMIT = "limit"
CURSOR = "cursor"
CURSOR_LIMIT = 500
LONG_CURSOR = "A" * CURSOR_LIMIT
PAIR = 2
ID = "id"
PLACED = 5


def ids_of(page: dict[str, Any]) -> list[str]:
    """Name the orders of a page, in the order it shows them."""
    return [order[ID] for order in page[ORDERS]]


def follow(shop: Shop, *, limit: int) -> list[dict[str, Any]]:
    """Read every page of the list, from the first to the last."""
    pages: list[dict[str, Any]] = []
    query: dict[str, str | int] = {LIMIT: limit}
    while True:
        page: dict[str, Any] = shop.page(**query).json()
        pages.append(page)
        if page[NEXT_CURSOR] is None:
            return pages
        query = {LIMIT: limit, CURSOR: page[NEXT_CURSOR]}


def test_no_orders_make_an_empty_page(shop: Shop) -> None:
    """A service with no order answers an empty list and no next page."""
    response = shop.page()

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {ORDERS: [], NEXT_CURSOR: None}


def test_orders_are_listed_oldest_first(
    shop: Shop,
) -> None:
    """Each listed order is what reading it answers, oldest first."""
    placed = [shop.place() for _ in range(PLACED)]

    page = shop.page().json()

    assert page == {ORDERS: placed, NEXT_CURSOR: None}


def test_a_page_holds_the_default_limit(shop: Shop) -> None:
    """Without a limit, a page holds ``DEFAULT_LIMIT`` orders."""
    placed = [shop.place()[ID] for _ in range(DEFAULT_LIMIT + 1)]

    first = shop.page().json()
    second = shop.page(cursor=first[NEXT_CURSOR]).json()

    assert ids_of(first) == placed[:DEFAULT_LIMIT]
    assert ids_of(second) == placed[DEFAULT_LIMIT:]
    assert second[NEXT_CURSOR] is None


def test_the_cursor_of_a_page_starts_the_next_one(shop: Shop) -> None:
    """Following the cursors lists each order once, and ends with ``null``."""
    placed = [shop.place()[ID] for _ in range(PLACED)]

    pages = follow(shop, limit=2)

    assert [ids_of(page) for page in pages] == [
        placed[:2],
        placed[2:4],
        placed[4:],
    ]
    assert [page[NEXT_CURSOR] is None for page in pages] == [
        False,
        False,
        True,
    ]


def test_the_last_page_has_no_next_cursor(
    shop: Shop,
) -> None:
    """With as many orders as the limit, there is nothing to follow."""
    for _ in range(PAIR):
        shop.place()

    page = shop.page(limit=PAIR).json()

    assert len(page[ORDERS]) == PAIR
    assert page[NEXT_CURSOR] is None


def test_an_order_placed_between_pages_is_found(
    shop: Shop,
) -> None:
    """A new order comes last, so the pages already read stay as they were."""
    placed = [shop.place()[ID] for _ in range(2)]
    first = shop.page(limit=1).json()
    placed.append(shop.place()[ID])

    second = shop.page(cursor=first[NEXT_CURSOR]).json()

    assert ids_of(first) == placed[:1]
    assert ids_of(second) == placed[1:]


def test_the_limit_may_be_the_maximum(shop: Shop) -> None:
    """The maximum is allowed."""
    assert shop.page(limit=MAX_LIMIT).status_code == HTTPStatus.OK


@pytest.mark.parametrize("limit", [0, -1, MAX_LIMIT + 1, "many", ""])
def test_a_limit_out_of_bounds_is_unprocessable(
    shop: Shop,
    limit: int | str,
) -> None:
    """A limit under one, over the maximum or not a number fails validation."""
    response = shop.page(limit=limit)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert response.headers["content-type"] == PROBLEM
    assert [found["loc"] for found in response.json()["errors"]] == [
        ["query", "limit"],
    ]


@pytest.mark.parametrize(
    "cursor",
    ["garbage", "AZaPPhwqez2OT1prfI2eDx", "AZaPPhwqez2OT1prfI2eD!"],
)
def test_a_cursor_nobody_gave_is_unprocessable(
    shop: Shop,
    cursor: str,
) -> None:
    """A made-up cursor is a problem, not an empty page."""
    response = shop.page(cursor=cursor)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["detail"] == "The cursor is not valid."


def test_a_very_long_cursor_fails_validation(shop: Shop) -> None:
    """The cursor's length is bounded, before anything reads it."""
    response = shop.page(cursor=LONG_CURSOR)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert [found["loc"] for found in response.json()["errors"]] == [
        ["query", "cursor"],
    ]
