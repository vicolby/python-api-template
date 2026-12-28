"""The exchange-rates client, against a transport that never leaves memory."""

import dataclasses
from decimal import Decimal
from http import HTTPStatus
from typing import Final, Self

import httpx2
import pytest

from app.services.rates import (
    ExchangeRates,
    RatesUnavailableError,
    UnknownCurrencyError,
    close_exchange_rates,
    get_exchange_rates,
)

EURO: Final = "EUR"
RATES: Final = "rates"
QUOTE: Final = 0.93502


@dataclasses.dataclass
class Api:
    """The rates API: answers every request alike, and remembers them."""

    answer: httpx2.Response | Exception
    seen: list[httpx2.Request] = dataclasses.field(default_factory=list)

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        """Serve one request, as the transport asks."""
        self.seen.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    @classmethod
    def quoting(cls, code: str, rate: float) -> Self:
        """Build an API that quotes the rate of the currency."""
        body = {"amount": 1.0, "base": "USD", RATES: {code: rate}}
        return cls(httpx2.Response(HTTPStatus.OK, json=body))

    def client(self) -> ExchangeRates:
        """Build the client of this API."""
        return ExchangeRates(
            httpx2.AsyncClient(
                transport=httpx2.MockTransport(self),
                base_url="https://rates.test",
            ),
        )


@pytest.mark.anyio
@pytest.mark.parametrize("code", [EURO, "eur"])
async def test_asks_for_the_rate_of_one_dollar(code: str) -> None:
    """The request names the base and the currency, in capitals."""
    api = Api.quoting(EURO, QUOTE)

    rate = await api.client().usd_to(code)

    assert rate == Decimal(str(QUOTE))
    assert [str(request.url) for request in api.seen] == [
        "https://rates.test/v1/latest?base=USD&symbols=EUR",
    ]


@pytest.mark.anyio
async def test_dollars_need_no_request() -> None:
    """One dollar is one dollar, and the API is not asked."""
    api = Api.quoting(EURO, QUOTE)

    assert await api.client().usd_to("usd") == Decimal(1)
    assert api.seen == []


@pytest.mark.anyio
async def test_unknown_currency_is_reported() -> None:
    """The API's 404 means it does not quote the currency."""
    api = Api(httpx2.Response(HTTPStatus.NOT_FOUND, json={"message": "no"}))

    with pytest.raises(UnknownCurrencyError, match="XXX"):
        await api.client().usd_to("XXX")


@pytest.mark.anyio
@pytest.mark.parametrize(
    "answer",
    [
        httpx2.Response(HTTPStatus.INTERNAL_SERVER_ERROR),
        httpx2.Response(HTTPStatus.OK, text="not json"),
        httpx2.Response(HTTPStatus.OK, json={RATES: {}}),
        httpx2.Response(HTTPStatus.OK, json={RATES: {EURO: 0}}),
        httpx2.Response(HTTPStatus.OK, json={RATES: {EURO: "many"}}),
    ],
)
async def test_an_unusable_answer_is_unavailable(
    answer: httpx2.Response,
) -> None:
    """A failing API, or an answer without a positive rate, is unavailable."""
    with pytest.raises(RatesUnavailableError):
        await Api(answer).client().usd_to(EURO)


@pytest.mark.anyio
async def test_a_network_failure_is_unavailable() -> None:
    """A request that cannot be made is unavailable, not a crash."""
    api = Api(httpx2.ConnectError("no route"))

    with pytest.raises(RatesUnavailableError, match="no route"):
        await api.client().usd_to(EURO)


@pytest.mark.anyio
async def test_client_is_built_once_then_closed() -> None:
    """The cached client is the one that shutdown closes."""
    rates = get_exchange_rates()

    assert get_exchange_rates() is rates
    await close_exchange_rates()
    assert rates.client.is_closed
    assert get_exchange_rates() is not rates
    await close_exchange_rates()
