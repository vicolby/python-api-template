"""The pauses between the attempts of the exchange-rates client."""

from http import HTTPStatus
from typing import Final
from unittest.mock import patch

import httpx
import pytest

from app.services.rates import RatesUnavailableError
from app.services.retry import MAX_BACKOFF
from tests.services.rates_api import EURO, Api, quote

BACKOFF: Final = 1.0
FLOORS: Final = (1.0, 2.0, 4.0, 8.0, 16.0)
BAD_GATEWAY: Final = httpx.Response(HTTPStatus.BAD_GATEWAY)
JITTER: Final = 0.25
JITTERED_PAUSES: Final = (1.25, 2.25, 4.25)


@pytest.mark.anyio
async def test_pauses_double_and_are_bounded() -> None:
    """Each pause is the base doubled, plus up to the base of jitter."""
    api = Api.answering(BAD_GATEWAY)

    client = api.client(attempts=len(FLOORS) + 1, backoff=BACKOFF)

    with pytest.raises(RatesUnavailableError):
        await client.usd_to(EURO)

    assert len(api.pauses) == len(FLOORS)
    for pause, floor in zip(api.pauses, FLOORS, strict=True):
        assert min(floor, MAX_BACKOFF) <= pause
        assert pause <= min(floor + BACKOFF, MAX_BACKOFF)


@pytest.mark.anyio
async def test_the_pauses_have_jitter() -> None:
    """The documented additive jitter changes every uncapped delay."""
    api = Api.answering(BAD_GATEWAY)

    with (
        patch("random.uniform", side_effect=lambda _low, high: high * JITTER),
        pytest.raises(RatesUnavailableError),
    ):
        await api.client(
            attempts=len(JITTERED_PAUSES) + 1,
            backoff=BACKOFF,
        ).usd_to(EURO)

    assert tuple(api.pauses) == JITTERED_PAUSES


@pytest.mark.anyio
async def test_retries_are_logged_without_the_message(
    log_messages: list[str],
) -> None:
    """A retry says that it happened, never what the failure said."""
    api = Api.answering(httpx.ConnectError("rates.internal:443"), quote())

    await api.client().usd_to(EURO)

    assert "The request failed, trying again\n" in log_messages
    assert all("rates.internal" not in message for message in log_messages)


@pytest.mark.anyio
async def test_the_cause_is_the_last_failure() -> None:
    """The cause tells what the last attempt met, for the logs."""
    api = Api.answering(httpx.ConnectError("no route"), BAD_GATEWAY)

    with pytest.raises(RatesUnavailableError) as raised:
        await api.client(attempts=2).usd_to(EURO)

    assert isinstance(raised.value.__cause__, httpx.HTTPStatusError)
