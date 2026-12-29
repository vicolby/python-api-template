"""Properties of the order rules that hold for any lines and any rate."""

from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st
from returns.pipeline import is_successful

from app.modules.orders.domain import (
    PROMO_DISCOUNTS,
    convert,
    next_status,
    price,
)
from app.modules.orders.models import Line, Status

money = st.decimals(
    min_value=Decimal("0.01"),
    max_value=Decimal("100000.00"),
    places=2,
)
lines = st.lists(
    st.builds(
        Line,
        sku=st.text(min_size=1),
        unit_price=money,
        quantity=st.integers(min_value=1, max_value=1000),
    ),
    min_size=1,
    max_size=10,
)
codes = st.sampled_from(sorted(PROMO_DISCOUNTS))
statuses = st.sampled_from(Status)
CENT = Decimal("0.01")


@given(order_lines=lines, code=st.none() | codes)
def test_total_is_subtotal_less_discount_plus_tax(
    order_lines: list[Line],
    code: str | None,
) -> None:
    """The four amounts always add up, whatever was ordered."""
    pricing = price(order_lines, code).unwrap()

    assert pricing.total == pricing.subtotal - pricing.discount + pricing.tax


@given(order_lines=lines, code=st.none() | codes)
def test_amounts_are_whole_cents_and_not_negative(
    order_lines: list[Line],
    code: str | None,
) -> None:
    """No amount has a fraction of a cent, and the discount stays in bounds."""
    pricing = price(order_lines, code).unwrap()

    for amount in (pricing.discount, pricing.tax, pricing.total):
        assert amount == amount.quantize(CENT)
        assert amount >= 0
    assert pricing.discount <= pricing.subtotal


@given(order_lines=lines)
def test_no_promo_code_means_no_discount(order_lines: list[Line]) -> None:
    """Without a code the customer pays the subtotal plus tax."""
    assert price(order_lines, None).unwrap().discount == 0


@given(order_lines=lines, code=codes)
def test_a_promo_code_never_raises_the_total(
    order_lines: list[Line],
    code: str,
) -> None:
    """A discounted order never costs more than the same order without it."""
    full = price(order_lines, None).unwrap()

    assert price(order_lines, code).unwrap().total <= full.total


@given(amount=money)
def test_a_rate_of_one_changes_nothing(amount: Decimal) -> None:
    """One dollar for one dollar leaves the amount as it was."""
    assert convert(amount, Decimal(1)) == amount


@given(
    amount=money,
    rate=st.decimals(min_value=Decimal("0.0001"), max_value=1000, places=4),
)
def test_converted_amounts_are_whole_cents(
    amount: Decimal,
    rate: Decimal,
) -> None:
    """The converted amount has no fraction of a cent, and is not negative."""
    converted = convert(amount, rate)

    assert converted == converted.quantize(CENT)
    assert converted >= 0


@given(current=statuses, target=statuses)
def test_orders_only_move_forward(current: Status, target: Status) -> None:
    """Nothing leaves shipped or cancelled, and nothing returns to new."""
    outcome = next_status(current, target)

    if current in {Status.SHIPPED, Status.CANCELLED}:
        assert not is_successful(outcome)
    if target is Status.NEW or current is target:
        assert not is_successful(outcome)
