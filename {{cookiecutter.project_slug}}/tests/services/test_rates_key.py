"""The API key of the rates client is sent, and told to nobody else."""

import logging
from typing import TYPE_CHECKING, Final

import httpx
import pytest

from app.core.config import get_settings
from app.services.rates import RatesUnavailableError, get_exchange_rates
from tests.core.secrets import KEY
from tests.services.rates_api import Api

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from app.services.rates import ExchangeRates

KEY_VARIABLE: Final = "{{ cookiecutter.__env_prefix }}RATES_API_KEY"


@pytest.fixture
async def keyed(
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[ExchangeRates]:
    """Build the client from settings that hold a key."""
    monkeypatch.setenv(KEY_VARIABLE, KEY)
    get_settings.cache_clear()
    get_exchange_rates.cache_clear()
    rates = get_exchange_rates()
    yield rates
    get_settings.cache_clear()
    get_exchange_rates.cache_clear()
    await rates.aclose()


@pytest.mark.anyio
async def test_the_key_is_sent_as_a_bearer_token(
    keyed: ExchangeRates,
) -> None:
    """The client of the settings authorizes its requests with the key."""
    assert keyed.client.headers["Authorization"] == f"Bearer {KEY}"


@pytest.mark.anyio
async def test_without_a_key_nothing_is_sent() -> None:
    """The public API needs none, so no authorization header is made up."""
    rates = get_exchange_rates()

    assert "Authorization" not in rates.client.headers
    get_exchange_rates.cache_clear()
    await rates.aclose()


@pytest.mark.anyio
async def test_the_key_is_not_in_the_repr_of_the_client(
    keyed: ExchangeRates,
) -> None:
    """Printing the client shows no key."""
    assert KEY not in repr(keyed)
    assert KEY not in str(keyed)


@pytest.mark.anyio
async def test_a_failing_api_does_not_echo_the_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The error and its problem detail leave out the request headers."""
    api = Api.answering(httpx.Response(httpx.codes.UNAUTHORIZED))
    client = api.client()
    client.client.headers["Authorization"] = f"Bearer {KEY}"

    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(RatesUnavailableError) as failed,
    ):
        await client.usd_to("EUR")

    assert KEY not in str(failed.value)
    assert KEY not in failed.value.detail
    assert KEY not in caplog.text
