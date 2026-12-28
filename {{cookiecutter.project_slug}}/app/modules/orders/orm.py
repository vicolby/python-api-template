"""The orders table."""

import uuid
from decimal import Decimal
from typing import Any, Final

from sqlalchemy import Enum, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixin import TimestampMixin
from app.modules.orders.models import Status

STATUS_LENGTH: Final = 16
PROMO_LENGTH: Final = 32
DOLLAR_DIGITS: Final = 14
CUSTOMER_DIGITS: Final = 20
RATE_DIGITS: Final = 18
RATE_DECIMALS: Final = 8
CENTS: Final = 2

type Lines = list[dict[str, Any]]
"""The lines of an order, as stored in its JSON column."""


class OrderRow(TimestampMixin, Base):
    """One order: its lines as JSON, its prices in dollars and in currency."""

    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    status: Mapped[Status] = mapped_column(
        Enum(
            Status,
            name="status",
            native_enum=False,
            length=STATUS_LENGTH,
            values_callable=lambda statuses: [
                status.value for status in statuses
            ],
        ),
    )
    lines: Mapped[Lines] = mapped_column(JSONB)
    promo_code: Mapped[str | None] = mapped_column(String(PROMO_LENGTH))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(DOLLAR_DIGITS, CENTS))
    discount: Mapped[Decimal] = mapped_column(Numeric(DOLLAR_DIGITS, CENTS))
    tax: Mapped[Decimal] = mapped_column(Numeric(DOLLAR_DIGITS, CENTS))
    total: Mapped[Decimal] = mapped_column(Numeric(DOLLAR_DIGITS, CENTS))
    customer_currency: Mapped[str] = mapped_column(String(3))
    exchange_rate: Mapped[Decimal] = mapped_column(
        Numeric(RATE_DIGITS, RATE_DECIMALS)
    )
    customer_total: Mapped[Decimal] = mapped_column(
        Numeric(CUSTOMER_DIGITS, CENTS)
    )
