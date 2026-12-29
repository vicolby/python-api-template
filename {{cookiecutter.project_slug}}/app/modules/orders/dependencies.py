"""What the orders routes depend on, built for each request."""

from typing import Annotated

from fastapi import Depends

from app.db.engine import SessionDep
from app.hub import MessageHub
from app.modules.orders.repository import IdempotencyKeys, OrderRepository
from app.modules.orders.service import OrderService
from app.services.rates import ExchangeRates, get_exchange_rates


def get_service(
    session: SessionDep,
    rates: Annotated[ExchangeRates, Depends(get_exchange_rates)],
) -> OrderService:
    """Build the service on the request's session, announcing on the hub."""
    return OrderService(
        repository=OrderRepository(session),
        keys=IdempotencyKeys(session),
        rates=rates,
        publish=MessageHub.publish,
    )


OrderServiceDep = Annotated[OrderService, Depends(get_service)]
"""The service, as a route parameter: ``service: OrderServiceDep``."""
