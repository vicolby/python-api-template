"""Converting dollars to the customer's currency: a pure function."""

from decimal import Decimal

from app.modules.orders.domain import convert, round_rate


def test_convert_multiplies_by_the_rate() -> None:
    """43.72 dollars at 0.9 is 39.348 euros, which rounds up to 39.35."""
    assert convert(Decimal("43.72"), Decimal("0.9")) == Decimal("39.35")


def test_convert_rounds_halves_up() -> None:
    """Half a cent rounds up, not to the even cent."""
    assert convert(Decimal("0.05"), Decimal("0.1")) == Decimal("0.01")


def test_rates_are_kept_to_eight_decimals() -> None:
    """A rate has the decimals the table stores, so a read matches a write."""
    assert str(round_rate(Decimal("0.9"))) == "0.90000000"
    assert round_rate(Decimal("0.123456785")) == Decimal("0.12345679")
