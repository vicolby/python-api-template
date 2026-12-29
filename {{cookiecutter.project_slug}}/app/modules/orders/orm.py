"""The orders table and the idempotency keys of orders."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Final

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixin import TimestampMixin
from app.modules.orders.models import Status

STATUS_LENGTH: Final = 16
KEY_LENGTH: Final = 255
FINGERPRINT_LENGTH: Final = 64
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


class IdempotencyKeyRow(Base):
    """The idempotency key an order was placed with, and its request.

    A key is unique, so it places one order. Rows are never expired: delete
    the old ones to end a key's life, and its next use places a new order.
    """

    __tablename__ = "order_idempotency_keys"

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"),
        primary_key=True,
    )
    key: Mapped[str] = mapped_column(String(KEY_LENGTH), unique=True)
    fingerprint: Mapped[str] = mapped_column(String(FINGERPRINT_LENGTH))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    order: Mapped[OrderRow] = relationship(lazy="raise")
    """Never read: it tells SQLAlchemy to write an order before its key."""
