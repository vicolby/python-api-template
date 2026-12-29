"""What the orders API reads and answers."""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Final, Self

from fastapi import Header, Query
from pydantic import Field

from app.core.schemas import BaseSchema
from app.modules.orders.domain import MAX_LIMIT
from app.modules.orders.models import Line, Status

if TYPE_CHECKING:
    from app.modules.orders.models import Order, Page

SKU_LENGTH: Final = 64
SKU_PATTERN: Final = r"^[^\x00]+$"
"""Any text but a null character, which PostgreSQL cannot store in JSONB."""
PROMO_LENGTH: Final = 32
KEY_LENGTH: Final = 255
CURSOR_LENGTH: Final = 22

Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
"""A three-letter ISO 4217 currency code."""
IdempotencyKeyHeader = Annotated[
    str | None,
    Header(
        min_length=1,
        max_length=KEY_LENGTH,
        pattern=r"^[\x21-\x7e]+$",
        description=(
            "Makes placing the order safe to retry: the same key and request "
            "answer the same order, and the same key with another request is "
            "refused."
        ),
    ),
]
"""The ``Idempotency-Key`` header: visible ASCII, at most 255 characters."""
LimitQuery = Annotated[
    int,
    Query(
        ge=1,
        le=MAX_LIMIT,
        description="The most orders to answer.",
    ),
]
"""The ``limit`` query parameter, at most ``MAX_LIMIT`` orders."""
CursorQuery = Annotated[
    str | None,
    Query(
        max_length=CURSOR_LENGTH,
        description="The ``next_cursor`` of the previous page.",
    ),
]
"""The ``cursor`` query parameter: what the previous page answered."""


class LineSchema(BaseSchema):
    """A product ordered, priced in US dollars."""

    sku: str = Field(
        min_length=1,
        max_length=SKU_LENGTH,
        pattern=SKU_PATTERN,
    )
    unit_price: Decimal = Field(gt=0, max_digits=8, decimal_places=2)
    quantity: int = Field(ge=1, le=1000)

    def to_line(self) -> Line:
        """Return the line the domain works with."""
        return Line(
            sku=self.sku,
            unit_price=self.unit_price,
            quantity=self.quantity,
        )


class OrderCreate(BaseSchema):
    """An order to place; the API calls its lines ``items``."""

    lines: list[LineSchema] = Field(
        alias="items",
        min_length=1,
        max_length=100,
    )
    customer_currency: Currency
    promo_code: str | None = Field(
        default=None, min_length=1, max_length=PROMO_LENGTH
    )


class StatusUpdate(BaseSchema):
    """The status to move an order to."""

    status: Status


class OrderRead(BaseSchema):
    """An order: prices in US dollars, and the total in the currency.

    The API calls its lines ``items``.
    """

    id: uuid.UUID
    status: Status
    lines: list[LineSchema] = Field(alias="items")
    promo_code: str | None
    subtotal_usd: Decimal
    discount_usd: Decimal
    tax_usd: Decimal
    total_usd: Decimal
    customer_currency: str
    exchange_rate: Decimal
    customer_total: Decimal

    @classmethod
    def from_order(cls, order: Order) -> Self:
        """Describe the order to the customer."""
        return cls(
            id=order.id,
            status=order.status,
            items=[
                LineSchema(
                    sku=line.sku,
                    unit_price=line.unit_price,
                    quantity=line.quantity,
                )
                for line in order.lines
            ],
            promo_code=order.promo_code,
            subtotal_usd=order.pricing.subtotal,
            discount_usd=order.pricing.discount,
            tax_usd=order.pricing.tax,
            total_usd=order.pricing.total,
            customer_currency=order.customer_currency,
            exchange_rate=order.exchange_rate,
            customer_total=order.customer_total,
        )


class OrderPage(BaseSchema):
    """A page of orders, by id, and the cursor of the next page."""

    orders: list[OrderRead]
    next_cursor: str | None = Field(
        description="Pass it as `cursor` for the next page; null on the last.",
    )

    @classmethod
    def from_page(cls, page: Page) -> Self:
        """Describe the page to the customer."""
        return cls(
            orders=[OrderRead.from_order(order) for order in page.orders],
            next_cursor=page.next_cursor,
        )
