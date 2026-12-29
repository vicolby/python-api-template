"""Steers Schemathesis towards requests the orders API can accept.

The OpenAPI document cannot say which currencies the service quotes, which
promo codes it knows, or which orders and cursors exist, so the requests it
generates are nearly all refused at once, and the paths that place, repeat,
move and page orders never run. For the requests that follow the document,
this swaps in what the service does know, keeping the rest as generated.
Requests that break the document are left alone: they must be refused.
"""

import dataclasses
import functools
import json
import uuid
import zlib
from typing import TYPE_CHECKING, Any, Final

from requests.structures import CaseInsensitiveDict
from schemathesis import Case, HookContext
from schemathesis.generation import GenerationMode

from app.modules.orders.domain import PROMO_DISCOUNTS, encode_cursor
from tests.modules.conftest import RATES

if TYPE_CHECKING:
    from schemathesis.schemas import BaseSchema

type Order = dict[str, Any]
type Request = Case[Any]

ORDERS: Final = "/v1/orders"
KEY_HEADER: Final = "Idempotency-Key"
KEYS: Final = ("checkout-a", "checkout-b", "checkout-c")
"""Few keys, so that a key is used again, with the same order or another."""
LINES: Final = "items"
CURRENCY: Final = "customer_currency"
PROMO: Final = "promo_code"
PLACED: Final = 3
CURRENCIES: Final = sorted(RATES)
PROMOS: Final = (None, *sorted(PROMO_DISCOUNTS))
NASTY: Final = (
    "\U0001f600",
    "\u202e",
    "'; DROP TABLE orders; --",
    r"\u0000",
    "%00",
)
"""Text the document allows, and the service must hold, not fail on."""
CENTS: Final = 100
PRICES: Final = 99_999_999
"""A price has at most eight digits, two of them after the point."""
POSITIVE: Final = GenerationMode.POSITIVE
EVERY_OTHER: Final = 2
EVERY_FOURTH: Final = 4
EVERY_FIFTH: Final = 5
LINES_IN_THREE: Final = 3


def kind(unknown: object) -> str:
    """Name what JSON does not hold, by its type, as its repr has an address."""
    return type(unknown).__name__


def first_order() -> Order:
    """Describe an order of two books, which the app places as it is."""
    book = {"sku": "book", "unit_price": "19.99", "quantity": 2}
    return {LINES: [book], CURRENCY: "EUR"}


def price_of(roll: int) -> str:
    """Name a price, up to the most the API takes, from a number."""
    return str((roll % PRICES + 1) / CENTS)


def fill(line: object, roll: int) -> object:
    """Price a generated line, and give one in three a nasty sku."""
    if not isinstance(line, dict):
        return line
    known = {"unit_price": price_of(roll)}
    if roll % LINES_IN_THREE == 0:
        known["sku"] = NASTY[roll % len(NASTY)]
    return line | known


def with_promo(order: Order, promo: str | None) -> Order:
    """Give the order the promo code, or none."""
    without = {name: part for name, part in order.items() if name != PROMO}
    return without if promo is None else without | {PROMO: promo}


def accepted(body: Order, roll: int) -> Order:
    """Fill a generated order with what the service knows, and no more.

    The quantities and the number of lines stay as generated.
    """
    order = body | {CURRENCY: CURRENCIES[roll % len(CURRENCIES)]}
    lines = body.get(LINES)
    if isinstance(lines, list):
        order[LINES] = [
            fill(line, roll + step) for step, line in enumerate(lines)
        ]
    return with_promo(order, PROMOS[roll % len(PROMOS)])


@dataclasses.dataclass(frozen=True)
class Steering:
    """The orders placed first, and the hook that points requests at them."""

    order_ids: tuple[uuid.UUID, ...]

    def map_case(self, _: HookContext, case: Request) -> Request:
        """Make a request that follows the document one the service accepts.

        What is swapped in follows from the request itself, so the same
        request is steered the same way, and the run does not change.
        """
        if case.meta is None or case.meta.generation.mode != POSITIVE:
            return case
        asked = (case.path_parameters, case.query, case.body)
        roll = zlib.crc32(json.dumps(asked, default=kind).encode())
        known = self.order_ids[roll % len(self.order_ids)]
        if "order_id" in case.path_parameters and roll % EVERY_OTHER:
            case.path_parameters["order_id"] = str(known)
        if case.operation.path == ORDERS and case.method == "GET":
            case.query = {"limit": 1 + roll % PLACED}
            if roll % EVERY_OTHER:
                case.query["cursor"] = encode_cursor(known)
        if case.operation.path == ORDERS and case.method == "POST":
            self.place(case, roll)
        return case

    def place(self, case: Request, roll: int) -> None:
        """Place an order: one in five as another was, one in four with a key.

        A key is used again by a different order only if few keys are used,
        and then most orders are refused as the key's first order was another.
        """
        if roll % EVERY_FIFTH == 0:
            case.body = first_order()
            case.headers = keyed(KEYS[0])
            return
        if isinstance(case.body, dict):
            case.body = accepted(case.body, roll)
        if roll % EVERY_FOURTH == 0:
            case.headers = keyed(KEYS[roll % len(KEYS)])


def keyed(key: str) -> CaseInsensitiveDict[str]:
    """Name the header that carries the idempotency key."""
    return CaseInsensitiveDict({KEY_HEADER: key})


def place_orders(schema: BaseSchema) -> tuple[uuid.UUID, ...]:
    """Place a few orders through the app, and name them.

    The first is placed with the first key, so that the key answers it.
    """
    post = schema[ORDERS]["POST"]
    first = post.Case(body=first_order(), headers=keyed(KEYS[0]))
    other = post.Case(body=first_order())
    placed = (
        first.call().json(),
        *(other.call().json() for _ in range(PLACED - 1)),
    )
    return tuple(uuid.UUID(order["id"]) for order in placed)


def steer(schema: BaseSchema) -> None:
    """Place a few orders, then point the generated requests at them."""
    steering = Steering(place_orders(schema))
    # A hook is given attributes, which a bound method does not take.
    schema.hook("map_case")(functools.partial(steering.map_case))
