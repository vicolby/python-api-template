"""What the orders API reads and answers."""

import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Final, Self

from pydantic import Field

from app.core.schemas import BaseSchema
from app.modules.orders.models import Line, Status

if TYPE_CHECKING:
    from app.modules.orders.models import Order

SKU_LENGTH: Final = 64
PROMO_LENGTH: Final = 32

Currency = Annotated[str, Field(pattern=r"^[A-Za-z]{3}$")]
"""A three-letter ISO 4217 currency code."""


class LineSchema(BaseSchema):
    """A product ordered, priced in US dollars."""

    sku: str = Field(min_length=1, max_length=SKU_LENGTH)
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
