"""Fixtures for the module tests: the app on a real database, with no network.

The exchange-rates API is replaced by a transport that answers from memory,
so no test reaches the network.
"""

import dataclasses
from http import HTTPStatus
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.rates import ExchangeRates, get_exchange_rates

if TYPE_CHECKING:
    from collections.abc import Iterator

    import httpx2
    from fastapi import FastAPI

RATES: Final = MappingProxyType({"EUR": 0.9, "JPY": 150.0})
"""The price of one US dollar in each currency the stub quotes."""
ORDERS: Final = "/v1/orders"
ID: Final = "id"


def answer_rates(request: httpx.Request) -> httpx.Response:
    """Answer like the rates API does, for the currencies of ``RATES``."""
    symbol = request.url.params["symbols"]
    if symbol not in RATES:
        return httpx.Response(HTTPStatus.NOT_FOUND, json={"message": "no"})
    return httpx.Response(
        HTTPStatus.OK,
        json={"base": "USD", "rates": {symbol: RATES[symbol]}},
    )


@pytest.fixture
def stub_rates() -> ExchangeRates:
    """Give a rates client whose transport answers from ``RATES``."""
    return ExchangeRates(
        httpx.AsyncClient(
            transport=httpx.MockTransport(answer_rates),
            base_url="https://rates.test",
        ),
    )


@pytest.fixture
def application(
    migrated_database: str,
    stub_rates: ExchangeRates,
) -> FastAPI:
    """Build the app on a migrated database, with the stubbed rates API."""
    assert migrated_database.startswith("postgresql")
    built = create_app()
    built.dependency_overrides[get_exchange_rates] = lambda: stub_rates
    return built


@pytest.fixture
def api(application: FastAPI) -> Iterator[TestClient]:
    """Serve the app."""
    with TestClient(application) as test_client:
        yield test_client


@dataclasses.dataclass(frozen=True)
class Shop:
    """A customer of the API: places orders, moves them, reads what follows."""

    api: TestClient

    def order(self, **changes: object) -> dict[str, Any]:
        """Describe an order of two books in euros, with the changes made."""
        books = {"sku": "book", "unit_price": "19.99", "quantity": 2}
        return {"items": [books], "customer_currency": "EUR"} | changes

    def post(
        self,
        *,
        key: str | None = None,
        **changes: object,
    ) -> httpx2.Response:
        """Ask for the order to be placed, with an idempotency key if given."""
        headers = {} if key is None else {"Idempotency-Key": key}
        return self.api.post(
            ORDERS,
            json=self.order(**changes),
            headers=headers,
        )

    def place(
        self,
        *,
        key: str | None = None,
        **changes: object,
    ) -> dict[str, Any]:
        """Place the order, expecting it to be created, and answer its JSON."""
        response = self.post(key=key, **changes)
        assert response.status_code == HTTPStatus.CREATED
        created: dict[str, Any] = response.json()
        return created

    def page(self, **query: str | int) -> httpx2.Response:
        """Ask for a page of orders, with the query parameters given."""
        return self.api.get(ORDERS, params=query)

    def read(self, order_id: str) -> httpx2.Response:
        """Ask for the order."""
        return self.api.get(f"{ORDERS}/{order_id}")

    def move(self, order_id: str, status: str) -> httpx2.Response:
        """Ask for the order to move to the status."""
        return self.api.put(
            f"{ORDERS}/{order_id}/status",
            json={"status": status},
        )


@pytest.fixture
def shop(api: TestClient) -> Shop:
    """Give a customer of the API."""
    return Shop(api)
