"""The orders tables: reading and writing, with no rule of its own."""

import dataclasses
from decimal import Decimal
from typing import TYPE_CHECKING, final

from sqlalchemy import func, select, update

from app.modules.orders.models import Line, Order, Placed, Pricing, Status
from app.modules.orders.orm import IdempotencyKeyRow, OrderRow

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession


def to_row(order: Order) -> OrderRow:
    """Turn an order into a row, with the prices as JSON-safe text."""
    return OrderRow(
        id=order.id,
        status=order.status,
        lines=[
            {
                "sku": line.sku,
                "unit_price": str(line.unit_price),
                "quantity": line.quantity,
            }
            for line in order.lines
        ],
        promo_code=order.promo_code,
        subtotal=order.pricing.subtotal,
        discount=order.pricing.discount,
        tax=order.pricing.tax,
        total=order.pricing.total,
        customer_currency=order.customer_currency,
        exchange_rate=order.exchange_rate,
        customer_total=order.customer_total,
    )


def from_row(row: OrderRow) -> Order:
    """Turn a row back into an order."""
    return Order(
        id=row.id,
        lines=tuple(
            Line(
                sku=line["sku"],
                unit_price=Decimal(line["unit_price"]),
                quantity=line["quantity"],
            )
            for line in row.lines
        ),
        promo_code=row.promo_code,
        status=row.status,
        pricing=Pricing(
            subtotal=row.subtotal,
            discount=row.discount,
            tax=row.tax,
            total=row.total,
        ),
        customer_currency=row.customer_currency,
        exchange_rate=row.exchange_rate,
        customer_total=row.customer_total,
    )


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class OrderRepository:
    """Stores orders through the session of the request."""

    session: AsyncSession

    def add(self, order: Order) -> None:
        """Stage a new order, written by the next ``commit``."""
        self.session.add(to_row(order))

    async def get(
        self,
        order_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> Order | None:
        """Return the order, or ``None``; ``for_update`` locks its row."""
        query = select(OrderRow).where(OrderRow.id == order_id)
        if for_update:
            query = query.with_for_update()
        row = await self.session.scalar(query)
        return None if row is None else from_row(row)

    async def list_after(
        self,
        after: uuid.UUID | None,
        count: int,
    ) -> list[Order]:
        """Return up to ``count`` orders by id, after ``after`` if given."""
        query = select(OrderRow).order_by(OrderRow.id).limit(count)
        if after is not None:
            query = query.where(OrderRow.id > after)
        rows = await self.session.scalars(query)
        return [from_row(row) for row in rows]

    async def set_status(self, order_id: uuid.UUID, status: Status) -> None:
        """Stage the new status of the order, written by the next ``commit``."""
        await self.session.execute(
            update(OrderRow)
            .where(OrderRow.id == order_id)
            .values(status=status),
        )

    async def commit(self) -> None:
        """End the transaction, writing everything staged in it."""
        await self.session.commit()


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class IdempotencyKeys:
    """Stores the idempotency keys orders were placed with.

    It works on the session of the request, as ``OrderRepository`` does, so
    a key is written in the transaction of its order.
    """

    session: AsyncSession

    def add(
        self,
        key: str,
        order_id: uuid.UUID,
        fingerprint: str,
    ) -> None:
        """Stage the key the order was placed with, written by ``commit``."""
        self.session.add(
            IdempotencyKeyRow(
                order_id=order_id,
                key=key,
                fingerprint=fingerprint,
            ),
        )

    async def lock(self, key: str) -> None:
        """Make other requests with the key wait, until this transaction ends.

        Two requests with one key then never both find it unused.
        """
        await self.session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))),
        )

    async def get(self, key: str) -> Placed | None:
        """Return the order the key placed and its request, or ``None``."""
        found = (
            await self.session.execute(
                select(OrderRow, IdempotencyKeyRow.fingerprint)
                .join(
                    IdempotencyKeyRow,
                    IdempotencyKeyRow.order_id == OrderRow.id,
                )
                .where(IdempotencyKeyRow.key == key),
            )
        ).first()
        if found is None:
            return None
        row, fingerprint = found
        return Placed(order=from_row(row), fingerprint=fingerprint)
