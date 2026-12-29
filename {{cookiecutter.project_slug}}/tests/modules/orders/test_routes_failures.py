"""What the orders API answers when an order cannot be placed."""

from http import HTTPStatus
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import httpx
import pytest

from app.services.rates import get_exchange_rates
from tests.problems import PROBLEM, problem
from tests.services.rates_api import Api

if TYPE_CHECKING:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from tests.modules.conftest import Shop

pytestmark = pytest.mark.docker

BOOK = MappingProxyType(
    {"sku": "book", "unit_price": "19.99", "quantity": 2},
)
LINES_KEY = "items"
CURRENCY_KEY = "customer_currency"


@pytest.mark.parametrize("code", ["FREE", "welcome10", " WELCOME10 "])
def test_unknown_promo_code_answers_unprocessable(
    shop: Shop,
    code: str,
) -> None:
    """The domain's failure becomes HTTP 422."""
    response = shop.post(promo_code=code)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == problem(
        HTTPStatus.UNPROCESSABLE_CONTENT,
        f"Unknown promo code: {code}",
    )


def test_a_null_in_a_sku_is_refused(shop: Shop) -> None:
    """PostgreSQL cannot store a null character in text, so it is refused."""
    line = dict(BOOK) | {"sku": "bo\x00ok"}

    response = shop.post(items=[line])

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert response.headers["content-type"] == PROBLEM


def test_unknown_currency_answers_unprocessable(shop: Shop) -> None:
    """A currency the rates API does not quote becomes HTTP 422."""
    response = shop.post(customer_currency="XXX")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert response.json() == problem(
        HTTPStatus.UNPROCESSABLE_CONTENT,
        "Unknown currency: XXX",
    )


def test_unavailable_rates_answer_unavailable(
    application: FastAPI,
    shop: Shop,
) -> None:
    """While the rates API fails, the customer is told, and nothing is kept."""
    api = Api.answering(httpx.Response(HTTPStatus.SERVICE_UNAVAILABLE))
    rates = api.client()
    application.dependency_overrides[get_exchange_rates] = lambda: rates

    response = shop.post()

    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json() == problem(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "Exchange rates are unavailable",
    )


@pytest.mark.parametrize(
    "changes",
    [
        {LINES_KEY: []},
        {CURRENCY_KEY: "EURO"},
        {CURRENCY_KEY: "E1R"},
        {CURRENCY_KEY: "eur"},
        {CURRENCY_KEY: "EuR"},
        {"promo_code": ""},
        {"extra": 1},
        {LINES_KEY: [BOOK | {"quantity": 0}]},
        {LINES_KEY: [BOOK | {"unit_price": "0"}]},
        {LINES_KEY: [BOOK | {"unit_price": "1.234"}]},
        {LINES_KEY: [BOOK | {"sku": ""}]},
    ],
)
def test_invalid_order_answers_unprocessable(
    shop: Shop,
    changes: dict[str, Any],
) -> None:
    """Empty, malformed and unknown fields fail schema validation."""
    response = shop.post(**changes)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert response.headers["content-type"] == PROBLEM
    body = response.json()
    assert body["title"] == "Unprocessable Content"
    assert body["detail"] == "The request is not valid."
    assert body["errors"]


def test_missing_fields_answer_unprocessable(api: TestClient) -> None:
    """An empty body fails schema validation."""
    response = api.post("/v1/orders", json={})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT


def test_malformed_order_id_answers_unprocessable(shop: Shop) -> None:
    """An id that is no UUID fails validation before any lookup."""
    response = shop.read("1")

    assert response.status_code == HTTPStatus.UNPROCESSABLE_CONTENT
    assert [found["loc"] for found in response.json()["errors"]] == [
        ["path", "order_id"],
    ]
