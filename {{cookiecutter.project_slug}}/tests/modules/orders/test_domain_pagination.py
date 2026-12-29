"""Cutting the orders a repository fetched into a page."""

import dataclasses
import uuid
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.modules.orders.domain import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    decode_cursor,
    encode_cursor,
    paginate,
)
from app.modules.orders.models import Line, Order, Pricing, Status

PRICING = Pricing(
    subtotal=Decimal("1.00"),
    discount=Decimal("0.00"),
    tax=Decimal("0.08"),
    total=Decimal("1.08"),
)
BASE = Order(
    id=uuid.UUID(int=0),
    lines=(Line(sku="pen", unit_price=Decimal("1.00"), quantity=1),),
    promo_code=None,
    status=Status.NEW,
    pricing=PRICING,
    customer_currency="USD",
    exchange_rate=Decimal(1),
    customer_total=Decimal("1.08"),
)


def orders_numbered(count: int) -> list[Order]:
    """Make orders whose ids are ``1`` to ``count``, in that order."""
    return [
        dataclasses.replace(BASE, id=uuid.UUID(int=number))
        for number in range(1, count + 1)
    ]


def test_the_limits_are_sane() -> None:
    """A page has a default size that fits under its maximum."""
    assert 1 <= DEFAULT_LIMIT <= MAX_LIMIT
    assert (DEFAULT_LIMIT, MAX_LIMIT) == (20, 100)


def test_a_spare_order_points_to_the_next_page() -> None:
    """The spare order is not shown, and its predecessor is the cursor."""
    fetched = orders_numbered(3)

    page = paginate(fetched, 2)

    assert page.orders == tuple(fetched[:2])
    assert page.next_cursor == encode_cursor(fetched[1].id)


def test_a_page_without_a_spare_order_is_last() -> None:
    """With no spare order, nothing follows."""
    fetched = orders_numbered(2)

    page = paginate(fetched, 2)

    assert page.orders == tuple(fetched)
    assert page.next_cursor is None


def test_a_short_page_is_the_last() -> None:
    """Fewer orders than the limit means the end of the list."""
    page = paginate(orders_numbered(1), 5)

    assert len(page.orders) == 1
    assert page.next_cursor is None


def test_no_orders_make_an_empty_last_page() -> None:
    """An empty list is a page too, and nothing follows it."""
    page = paginate([], DEFAULT_LIMIT)

    assert page.orders == ()
    assert page.next_cursor is None


@pytest.mark.parametrize("limit", [1, 2, 3])
def test_a_page_never_shows_more_than_the_limit(limit: int) -> None:
    """The spare order is cut, whatever the limit."""
    assert len(paginate(orders_numbered(4), limit).orders) == limit


@given(
    total=st.integers(min_value=0, max_value=60),
    limit=st.integers(min_value=1, max_value=MAX_LIMIT),
)
def test_cursors_list_every_order_once_in_order(
    total: int,
    limit: int,
) -> None:
    """Pages chained by their cursors cover the list with no gap or repeat."""
    everything = orders_numbered(total)
    seen: list[Order] = []
    after: uuid.UUID | None = None
    for _ in range(total + 2):
        remaining = [
            order for order in everything if after is None or order.id > after
        ]
        page = paginate(remaining[: limit + 1], limit)
        seen.extend(page.orders)
        if page.next_cursor is None:
            break
        after = decode_cursor(page.next_cursor).unwrap()

    assert seen == everything
