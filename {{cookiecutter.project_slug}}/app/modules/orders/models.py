"""The order, its parts and the events announcing what happens to it."""

import dataclasses
import enum
from typing import TYPE_CHECKING, final

from app.core.events import Event

if TYPE_CHECKING:
    import uuid
    from decimal import Decimal


class Status(enum.StrEnum):
    """Where an order is in its life."""

    NEW = "new"
    PAID = "paid"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Line:
    """A product ordered, priced in US dollars."""

    sku: str
    unit_price: Decimal
    quantity: int


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Pricing:
    """What an order costs in US dollars: total = subtotal - discount + tax."""

    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """An order, priced in US dollars and shown in ``customer_currency``.

    ``exchange_rate`` is the price of one US dollar in the customer's
    currency when the order was placed, and ``customer_total`` is the total
    at that rate, so reading an order never asks the rates API again.
    """

    id: uuid.UUID
    lines: tuple[Line, ...]
    promo_code: str | None
    status: Status
    pricing: Pricing
    customer_currency: str
    exchange_rate: Decimal
    customer_total: Decimal


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Page:
    """One page of orders, and where the next one starts, if there is one.

    ``next_cursor`` is ``None`` on the last page.
    """

    orders: tuple[Order, ...]
    next_cursor: str | None


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Placed:
    """An order an idempotency key placed, and the request that did it.

    ``fingerprint`` identifies the request, so that the key's next use can
    tell a retry from a different request.
    """

    order: Order
    fingerprint: str


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class OrderCreated(Event):
    """An order was placed."""

    order_id: uuid.UUID
    customer_currency: str
    customer_total: Decimal


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class OrderStatusChanged(Event):
    """An order moved from one status to another."""

    order_id: uuid.UUID
    previous_status: Status
    status: Status
