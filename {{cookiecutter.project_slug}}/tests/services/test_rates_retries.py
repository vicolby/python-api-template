"""The exchange-rates client asks again when a failure may pass."""

from decimal import Decimal
from http import HTTPStatus
from typing import TYPE_CHECKING, Final

import httpx
import pytest

from app.services.rates import RatesUnavailableError
from tests.services.rates_api import EURO, QUOTE, Api, quote

if TYPE_CHECKING:
    from tests.services.rates_api import Answer

ATTEMPTS: Final = 4
FAILED: Final = 2
FAILURES: Final = (
    httpx.ConnectError("no route"),
    httpx.ReadTimeout("too slow"),
    httpx.RemoteProtocolError("cut off"),
    httpx.Response(HTTPStatus.INTERNAL_SERVER_ERROR),
    httpx.Response(HTTPStatus.BAD_GATEWAY),
    httpx.Response(HTTPStatus.SERVICE_UNAVAILABLE),
    httpx.Response(HTTPStatus.GATEWAY_TIMEOUT),
)


def failure_id(failure: Answer) -> str:
    """Name a failure for the report of the tests."""
    if isinstance(failure, httpx.Response):
        return str(failure.status_code)
    return type(failure).__name__


@pytest.mark.anyio
@pytest.mark.parametrize("failure", FAILURES, ids=failure_id)
async def test_a_transient_failure_is_asked_again(failure: Answer) -> None:
    """Once the failure has passed, the rate is the answer."""
    api = Api.answering(failure, failure, quote())

    rate = await api.client(attempts=ATTEMPTS).usd_to(EURO)

    assert rate == Decimal(str(QUOTE))
    assert len(api.seen) == FAILED + 1
    assert len(api.pauses) == FAILED


@pytest.mark.anyio
@pytest.mark.parametrize("failure", FAILURES, ids=failure_id)
async def test_a_failure_that_stays_is_unavailable(failure: Answer) -> None:
    """After the last attempt the caller is told the rates are unavailable."""
    api = Api.answering(failure)

    with pytest.raises(RatesUnavailableError):
        await api.client(attempts=ATTEMPTS).usd_to(EURO)

    assert len(api.seen) == ATTEMPTS
    assert len(api.pauses) == ATTEMPTS - 1


@pytest.mark.anyio
async def test_one_attempt_means_no_retry() -> None:
    """With a single attempt a failure is final, and nothing is waited for."""
    api = Api.answering(httpx.Response(HTTPStatus.BAD_GATEWAY), quote())

    with pytest.raises(RatesUnavailableError):
        await api.client(attempts=1).usd_to(EURO)

    assert len(api.seen) == 1
    assert not api.pauses
