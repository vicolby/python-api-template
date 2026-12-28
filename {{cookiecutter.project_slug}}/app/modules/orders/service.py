"""The orders shell: fetch, decide with the domain, persist, announce."""

import dataclasses
import uuid
from typing import TYPE_CHECKING, final

from returns.pipeline import is_successful
from returns.result import Failure, Result, Success

from app.modules.orders import domain
from app.modules.orders.exceptions import (
    InvalidTransitionError,
    OrderNotFoundError,
    UnknownPromoCodeError,
)
from app.modules.orders.models import (
    Line,
    Order,
    OrderCreated,
    OrderStatusChanged,
    Status,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from app.core.events import Publish
    from app.modules.orders.repository import OrderRepository
    from app.services.rates import ExchangeRates


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class OrderService:
    """Places orders, moves them through their statuses and announces both."""

    repository: OrderRepository
    rates: ExchangeRates
    publish: Publish

    async def create(
        self,
        *,
        lines: Sequence[Line],
        customer_currency: str,
        promo_code: str | None,
    ) -> Result[Order, UnknownPromoCodeError]:
        """Place an order, priced in dollars and shown in the currency.

        Raises:
            UnknownCurrencyError: the rates API does not quote the currency.
            RatesUnavailableError: the rates API could not be asked.
        """
        priced = domain.price(lines, promo_code)
        if not is_successful(priced):
            return Failure(priced.failure())
        pricing = priced.unwrap()
        currency = customer_currency.upper()
        rate = domain.round_rate(await self.rates.usd_to(currency))
        order = Order(
            id=uuid.uuid4(),
            lines=tuple(lines),
            promo_code=promo_code,
            status=Status.NEW,
            pricing=pricing,
            customer_currency=currency,
            exchange_rate=rate,
            customer_total=domain.convert(pricing.total, rate),
        )
        self.repository.add(order)
        await self.repository.commit()
        await self.publish(
            OrderCreated(
                order_id=order.id,
                customer_currency=order.customer_currency,
                customer_total=order.customer_total,
            ),
        )
        return Success(order)

    async def get(
        self, order_id: uuid.UUID
    ) -> Result[Order, OrderNotFoundError]:
        """Return the order, or fail when there is none."""
        order = await self.repository.get(order_id)
        if order is None:
            return Failure(OrderNotFoundError(f"No order {order_id}"))
        return Success(order)

    async def change_status(
        self,
        order_id: uuid.UUID,
        target: Status,
    ) -> Result[Order, OrderNotFoundError | InvalidTransitionError]:
        """Move the order to the target status, if its state machine allows."""
        order = await self.repository.get(order_id, for_update=True)
        if order is None:
            return Failure(OrderNotFoundError(f"No order {order_id}"))
        moved = domain.next_status(order.status, target)
        if not is_successful(moved):
            return Failure(moved.failure())
        await self.repository.set_status(order_id, target)
        await self.repository.commit()
        await self.publish(
            OrderStatusChanged(
                order_id=order_id,
                previous_status=order.status,
                status=target,
            ),
        )
        return Success(dataclasses.replace(order, status=target))
