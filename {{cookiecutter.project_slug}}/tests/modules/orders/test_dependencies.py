"""The dependencies of the orders routes."""

from typing import TYPE_CHECKING

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.hub import MessageHub
from app.modules.orders.dependencies import get_service

if TYPE_CHECKING:
    from app.services.rates import ExchangeRates


@pytest.mark.anyio
async def test_service_announces_on_the_hub(
    stub_rates: ExchangeRates,
) -> None:
    """The route's service publishes through the message hub."""
    engine = create_async_engine("postgresql+psycopg://unused/unused")

    async with AsyncSession(engine) as session:
        service = get_service(session, stub_rates)

    await engine.dispose()
    assert service.publish == MessageHub.publish
    assert service.rates is stub_rates
    assert service.repository.session is session
    assert service.keys.session is session
