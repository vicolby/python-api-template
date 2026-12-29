"""Pure order rules: pricing, the status state machine, pages and keys.

Pricing covers discounts and tax; pages are cut and named by cursor, and
requests are fingerprinted for their idempotency keys.

No IO and no clock: the service fetches what a rule needs, such as the
exchange rate, and passes it in as an argument.
"""

import base64
import hashlib
import json
import uuid
from decimal import ROUND_HALF_UP, Decimal
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from returns.pipeline import is_successful
from returns.result import Failure, Result, Success

from app.modules.orders.exceptions import (
    IdempotencyKeyReusedError,
    InvalidCursorError,
    InvalidTransitionError,
    UnknownPromoCodeError,
)
from app.modules.orders.models import Line, Order, Page, Pricing, Status

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping, Sequence

CENT: Final = Decimal("0.01")
RATE_STEP: Final = Decimal("0.00000001")
"""Rates are kept to eight decimals, as the orders table stores them."""
TAX_RATE: Final = Decimal("0.08")
"""Sales tax, charged on what is left after the discount."""
DEFAULT_LIMIT: Final = 20
"""How many orders a page holds when the caller does not say."""
MAX_LIMIT: Final = 100
"""The most orders a page may hold, whatever the caller asks."""
CURSOR_PADDING: Final = "=="
"""What a cursor leaves out: base64 of 16 bytes ends in two ``=``."""
CURSOR_ALTCHARS: Final = b"-_"
"""The URL-safe base64 alphabet, so a cursor needs no escaping in a query."""

type Shares = Mapping[str, Decimal]
type Moves = Mapping[Status, frozenset[Status]]

PROMO_DISCOUNTS: Final[Shares] = MappingProxyType(
    {
        "WELCOME10": Decimal("0.10"),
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
    share = PROMO_DISCOUNTS.get(promo_code)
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


def encode_cursor(order_id: uuid.UUID) -> str:
    """Name the place after an order, as text that is safe in a URL.

    The cursor is opaque to callers: they hand back what a page gave them.
    Orders are listed by id, so the id of the last order of a page is all
    the next page needs.
    """
    return (
        base64.b64encode(order_id.bytes, altchars=CURSOR_ALTCHARS)
        .decode()
        .removesuffix(CURSOR_PADDING)
    )


def decode_cursor(cursor: str) -> Result[uuid.UUID, InvalidCursorError]:
    """Read the id of the order a cursor comes after.

    Only the text ``encode_cursor`` writes is a cursor: anything else, such
    as a cursor with padding, one that was cut short or one that holds a
    character of another alphabet, is refused.
    """
    try:
        order_id = uuid.UUID(
            bytes=base64.b64decode(
                cursor + CURSOR_PADDING,
                altchars=CURSOR_ALTCHARS,
            ),
        )
    except ValueError:
        return Failure(InvalidCursorError("The cursor is not valid."))
    if encode_cursor(order_id) != cursor:
        return Failure(InvalidCursorError("The cursor is not valid."))
    return Success(order_id)


def paginate(orders: Sequence[Order], limit: int) -> Page:
    """Cut a page of ``limit`` orders from the orders that were fetched.

    The service fetches one order more than the page holds: that extra
    order is not shown, and only tells that another page follows, whose
    cursor comes after the last order shown.
    """
    shown = tuple(orders[:limit])
    if len(orders) > limit:
        return Page(orders=shown, next_cursor=encode_cursor(shown[-1].id))
    return Page(orders=shown, next_cursor=None)


def shortest(amount: Decimal) -> str:
    """Write an amount as short as it goes, without an exponent."""
    normal = amount.normalize()
    return f"{normal:f}"


def fingerprint(
    lines: Iterable[Line],
    customer_currency: str,
    promo_code: str | None,
) -> str:
    """Identify an order request, whatever the spelling of its JSON.

    Two requests that ask for the same order, such as one with a unit price
    of ``19.9`` and one of ``19.90``, have the same fingerprint. It is stored
    with an idempotency key, so its format must not change.
    """
    request = {
        "lines": [
            {
                "sku": line.sku,
                "unit_price": shortest(line.unit_price),
                "quantity": line.quantity,
            }
            for line in lines
        ],
        "customer_currency": customer_currency,
        "promo_code": promo_code,
    }
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def confirm_retry(
    stored: str,
    requested: str,
) -> Result[None, IdempotencyKeyReusedError]:
    """Accept a key's next use only if it repeats the request that used it."""
    if stored == requested:
        return Success(None)
    return Failure(
        IdempotencyKeyReusedError(
            "The Idempotency-Key was used with a different request."
        ),
    )
