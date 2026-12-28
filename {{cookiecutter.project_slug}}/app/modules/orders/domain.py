"""Pure order rules: pricing, discounts, tax and the status state machine.

No IO and no clock: the service fetches what a rule needs, such as the
exchange rate, and passes it in as an argument.
"""

from decimal import ROUND_HALF_UP, Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from returns.pipeline import is_successful
from returns.result import Failure, Result, Success

from app.modules.orders.exceptions import (
    InvalidTransitionError,
    UnknownPromoCodeError,
)
from app.modules.orders.models import Line, Pricing, Status

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

CENT: Final = Decimal("0.01")
RATE_STEP: Final = Decimal("0.00000001")
"""Rates are kept to eight decimals, as the orders table stores them."""
TAX_RATE: Final = Decimal("0.08")
"""Sales tax, charged on what is left after the discount."""

type Shares = Mapping[str, Decimal]
type Moves = Mapping[Status, frozenset[Status]]

PROMO_DISCOUNTS: Final[Shares] = MappingProxyType(
    {
        "WELCOME10": Decimal("0.10"),
        "SPRING25": Decimal("0.25"),
    }
)
"""The share of the subtotal each promo code takes off."""

TRANSITIONS: Final[Moves] = MappingProxyType(
    {
        Status.NEW: frozenset((Status.PAID, Status.CANCELLED)),
        Status.PAID: frozenset((Status.SHIPPED, Status.CANCELLED)),
        Status.SHIPPED: frozenset(),
        Status.CANCELLED: frozenset(),
    }
)
"""The statuses each status may move to: nothing leaves shipped or cancelled."""


def round_to_cents(amount: Decimal) -> Decimal:
    """Round to whole cents, with halves rounding up."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def subtotal(lines: Iterable[Line]) -> Decimal:
    """Add up the price of every line times its quantity."""
    return round_to_cents(
        sum(
            (line.unit_price * line.quantity for line in lines),
            start=Decimal(0),
        ),
    )


def discount(
    amount: Decimal,
    promo_code: str | None,
) -> Result[Decimal, UnknownPromoCodeError]:
    """Return what the promo code takes off the amount, none without a code."""
    if promo_code is None:
        return Success(round_to_cents(Decimal(0)))
    share = PROMO_DISCOUNTS.get(promo_code.strip().upper())
    if share is None:
        return Failure(
            UnknownPromoCodeError(f"Unknown promo code: {promo_code}")
        )
    return Success(round_to_cents(amount * share))


def price(
    lines: Iterable[Line],
    promo_code: str | None,
) -> Result[Pricing, UnknownPromoCodeError]:
    """Price the lines in US dollars: subtotal, discount, tax and total.

    The discount comes off first, and the tax is charged on what is left.
    """
    lines_total = subtotal(lines)
    outcome = discount(lines_total, promo_code)
    if not is_successful(outcome):
        return Failure(outcome.failure())
    taken_off = outcome.unwrap()
    tax = round_to_cents((lines_total - taken_off) * TAX_RATE)
    return Success(
        Pricing(
            subtotal=lines_total,
            discount=taken_off,
            tax=tax,
            total=lines_total - taken_off + tax,
        ),
    )


def round_rate(rate: Decimal) -> Decimal:
    """Keep an exchange rate to the decimals the orders table stores."""
    return rate.quantize(RATE_STEP, rounding=ROUND_HALF_UP)


def convert(amount: Decimal, rate: Decimal) -> Decimal:
    """Convert US dollars at the rate, rounded to cents of the new currency."""
    return round_to_cents(amount * rate)


def next_status(
    current: Status,
    target: Status,
) -> Result[Status, InvalidTransitionError]:
    """Move from the current status to the target, if the machine allows it."""
    if target in TRANSITIONS[current]:
        return Success(target)
    return Failure(
        InvalidTransitionError(
            f"An order cannot go from {current} to {target}"
        ),
    )
