"""The exchange-rates client, against a transport that never leaves memory."""

from decimal import Decimal
from http import HTTPStatus

import httpx
import pytest

from app.services.rates import (
    RatesUnavailableError,
    UnknownCurrencyError,
    close_exchange_rates,
    get_exchange_rates,
)
from tests.services.rates_api import EURO, QUOTE, RATES, Api


@pytest.mark.anyio
async def test_asks_for_the_rate_of_one_dollar() -> None:
    """The request names the base and the currency, in capitals."""
    api = Api.quoting(EURO, QUOTE)

    rate = await api.client().usd_to(EURO)

    assert rate == Decimal(str(QUOTE))
    assert [str(request.url) for request in api.seen] == [
        "https://rates.test/v1/latest?base=USD&symbols=EUR",
    ]


@pytest.mark.anyio
async def test_dollars_need_no_request() -> None:
    """One dollar is one dollar, and the API is not asked."""
    api = Api.quoting(EURO, QUOTE)

    assert await api.client().usd_to("USD") == Decimal(1)
    assert api.seen == []


@pytest.mark.anyio
async def test_unknown_currency_is_reported() -> None:
    """The API's 404 means it does not quote the currency."""
    api = Api.answering(
        httpx.Response(HTTPStatus.NOT_FOUND, json={"message": "no"}),
    )

    with pytest.raises(UnknownCurrencyError, match="XXX"):
        await api.client().usd_to("XXX")

    assert len(api.seen) == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(HTTPStatus.INTERNAL_SERVER_ERROR),
        httpx.Response(HTTPStatus.FORBIDDEN),
        httpx.Response(HTTPStatus.OK, text="not json"),
        httpx.Response(HTTPStatus.OK, json={RATES: {}}),
        httpx.Response(HTTPStatus.OK, json={RATES: {EURO: 0}}),
        httpx.Response(HTTPStatus.OK, json={RATES: {EURO: "many"}}),
    ],
)
async def test_an_unusable_answer_is_unavailable(
    answer: httpx.Response,
) -> None:
    """A failing API, or an answer without a positive rate, is unavailable."""
    with pytest.raises(RatesUnavailableError):
        await Api.answering(answer).client().usd_to(EURO)


@pytest.mark.anyio
async def test_a_network_failure_is_unavailable() -> None:
    """A request that cannot be made is unavailable, not a crash."""
    api = Api.answering(httpx.ConnectError("no route"))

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
