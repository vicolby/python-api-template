"""The orders table: reading and writing, with no rule of its own."""

import dataclasses
from decimal import Decimal
from typing import TYPE_CHECKING, final

from sqlalchemy import select, update

from app.modules.orders.models import Line, Order, Pricing, Status
from app.modules.orders.orm import OrderRow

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
