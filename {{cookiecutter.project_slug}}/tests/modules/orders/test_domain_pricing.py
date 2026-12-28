"""The pricing rules: pure functions, tested with plain values.

No fixture, fake or patch is needed, because the domain does no IO. Run
``make mutate`` to check that these tests notice every change to the rules.
"""

from decimal import Decimal

import pytest

from app.modules.orders.domain import discount, price, subtotal
from app.modules.orders.exceptions import UnknownPromoCodeError
from app.modules.orders.models import Line, Pricing

LINES = (
    Line(sku="book", unit_price=Decimal("19.99"), quantity=2),
    Line(sku="pen", unit_price=Decimal("5.00"), quantity=1),
)
HUNDRED = Decimal(100)
HALF_A_CENT = Decimal("0.05")


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (LINES, Decimal("44.98")),
        (LINES[:1], Decimal("39.98")),
        ((), Decimal(0)),
    ],
)
def test_subtotal_adds_price_times_quantity(
    lines: tuple[Line, ...],
    expected: Decimal,
) -> None:
    """Each line counts as many times as it was ordered."""
    assert subtotal(lines) == expected


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("WELCOME10", Decimal("10.00")),
        ("welcome10", Decimal("10.00")),
        ("  Welcome10 ", Decimal("10.00")),
        ("SPRING25", Decimal("25.00")),
        (None, Decimal(0)),
    ],
)
def test_promo_code_takes_its_percent_off(
    code: str | None,
    expected: Decimal,
) -> None:
    """A code is matched without regard to case or spaces, and none is free."""
    assert discount(HUNDRED, code).unwrap() == expected


def test_unknown_promo_code_is_a_failure_value() -> None:
    """A code the shop does not give fails, naming it."""
    error = discount(HUNDRED, "FREE").failure()

    assert isinstance(error, UnknownPromoCodeError)
    assert str(error) == "Unknown promo code: FREE"


def test_discount_rounds_halves_up() -> None:
    """Half a cent rounds up, not to the even cent."""
    assert discount(HALF_A_CENT, "WELCOME10").unwrap() == Decimal("0.01")


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        (
            None,
            Pricing(
                subtotal=Decimal("44.98"),
                discount=Decimal("0.00"),
                tax=Decimal("3.60"),
                total=Decimal("48.58"),
            ),
        ),
        (
            "WELCOME10",
            Pricing(
                subtotal=Decimal("44.98"),
                discount=Decimal("4.50"),
                tax=Decimal("3.24"),
                total=Decimal("43.72"),
            ),
        ),
    ],
)
def test_tax_is_charged_after_the_discount(
    code: str | None,
    expected: Pricing,
) -> None:
    """The discount comes off first, and 8% tax is charged on the rest."""
    assert price(LINES, code).unwrap() == expected


def test_price_fails_with_the_unknown_promo_code() -> None:
    """An unknown code fails the whole pricing."""
    assert isinstance(price(LINES, "FREE").failure(), UnknownPromoCodeError)
