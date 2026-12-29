"""The orders shell: fetch, decide with the domain, persist, announce."""

import dataclasses
import uuid
from typing import TYPE_CHECKING, final

from returns.pipeline import is_successful
from returns.result import Failure, Result, Success

from app.modules.orders import domain
from app.modules.orders.exceptions import (
    IdempotencyKeyReusedError,
    InvalidCursorError,
    InvalidTransitionError,
    OrderNotFoundError,
    UnknownPromoCodeError,
)
from app.modules.orders.models import (
    Line,
    Order,
    OrderCreated,
    OrderStatusChanged,
    Page,
    Pricing,
    Status,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from app.core.events import Publish
    from app.modules.orders.repository import (
        IdempotencyKeys,
        OrderRepository,
    )
    from app.services.rates import ExchangeRates


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class OrderService:
    """Places orders, moves them through their statuses and announces both."""

    repository: OrderRepository
    keys: IdempotencyKeys
    rates: ExchangeRates
    publish: Publish

    async def create(
        self,
        *,
        lines: Sequence[Line],
        customer_currency: str,
        promo_code: str | None,
        idempotency_key: str | None = None,
    ) -> Result[Order, UnknownPromoCodeError | IdempotencyKeyReusedError]:
        """Place an order, priced in dollars and shown in the currency.

        With an idempotency key, a request the key already placed answers
        that order and places none, and a different request is a failure.

        Raises:
            UnknownCurrencyError: the rates API does not quote the currency.
            RatesUnavailableError: the rates API could not be asked.
        """
        request = domain.fingerprint(lines, customer_currency, promo_code)
        if idempotency_key is not None:
            earlier = await self._earlier(idempotency_key, request)
            if earlier is not None:
                return earlier
        priced = domain.price(lines, promo_code)
        if not is_successful(priced):
            return Failure(priced.failure())
        order = await self._build(
            lines,
            customer_currency,
            promo_code,
            priced.unwrap(),
        )
        self.repository.add(order)
        if idempotency_key is not None:
            self.keys.add(idempotency_key, order.id, request)
        await self.repository.commit()
        await self.publish(
            OrderCreated(
                order_id=order.id,
                customer_currency=order.customer_currency,
                customer_total=order.customer_total,
            ),
        )
        return Success(order)

    async def list_page(
        self,
        *,
        limit: int,
        cursor: str | None,
    ) -> Result[Page, InvalidCursorError]:
        """Return up to ``limit`` orders, those after the cursor if given."""
        after = None
        if cursor is not None:
            decoded = domain.decode_cursor(cursor)
            if not is_successful(decoded):
                return Failure(decoded.failure())
            after = decoded.unwrap()
        orders = await self.repository.list_after(after, limit + 1)
        return Success(domain.paginate(orders, limit))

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

    async def _earlier(
        self,
        key: str,
        request: str,
    ) -> Result[Order, IdempotencyKeyReusedError] | None:
        """Answer a key that placed an order, or ``None`` for an unused key.

        Locking the key first makes a request that uses it at the same time
        wait for this one to end, and then find the order this one placed.
        """
        await self.keys.lock(key)
        placed = await self.keys.get(key)
        if placed is None:
            return None
        return domain.confirm_retry(placed.fingerprint, request).map(
            lambda _: placed.order,
        )

    async def _build(
        self,
        lines: Sequence[Line],
        customer_currency: str,
        promo_code: str | None,
        pricing: Pricing,
    ) -> Order:
        """Make a new order of the priced lines, at today's rate."""
        rate = domain.round_rate(await self.rates.usd_to(customer_currency))
        return Order(
            id=uuid.uuid7(),
            lines=tuple(lines),
            promo_code=promo_code,
            status=Status.NEW,
            pricing=pricing,
            customer_currency=customer_currency,
            exchange_rate=rate,
            customer_total=domain.convert(pricing.total, rate),
        )
