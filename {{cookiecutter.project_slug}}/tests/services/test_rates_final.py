"""The exchange-rates client does not ask again when it would not help."""

from http import HTTPStatus
from typing import Final

import httpx
import pytest

from app.services.rates import RatesUnavailableError, UnknownCurrencyError
from tests.services.rates_api import EURO, Api, quote

FAILED: Final = 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    "status",
    [
        HTTPStatus.BAD_REQUEST,
        HTTPStatus.UNAUTHORIZED,
        HTTPStatus.FORBIDDEN,
        HTTPStatus.REQUEST_TIMEOUT,
        HTTPStatus.TOO_MANY_REQUESTS,
    ],
)
async def test_a_client_error_is_final(status: HTTPStatus) -> None:
    """Asking again would not change a 4xx, so the API is asked once."""
    api = Api.answering(httpx.Response(status), quote())

    with pytest.raises(RatesUnavailableError):
        await api.client().usd_to(EURO)

    assert len(api.seen) == 1
    assert not api.pauses


@pytest.mark.anyio
async def test_an_unknown_currency_ends_the_retries() -> None:
    """A 404 that follows a transient failure is an unknown currency."""
    api = Api.answering(
        httpx.Response(HTTPStatus.SERVICE_UNAVAILABLE),
        httpx.Response(HTTPStatus.NOT_FOUND),
        quote(),
    )

    with pytest.raises(UnknownCurrencyError):
        await api.client().usd_to("XXX")

    assert len(api.seen) == FAILED + 1
    assert len(api.pauses) == FAILED


@pytest.mark.anyio
async def test_a_nonsense_answer_is_final() -> None:
    """An answer that is not a rate is not a failure that may pass."""
    api = Api.answering(httpx.Response(HTTPStatus.OK, text="not json"), quote())

    with pytest.raises(RatesUnavailableError):
        await api.client().usd_to(EURO)

    assert len(api.seen) == 1
