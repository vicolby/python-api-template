"""The settings that make the exchange-rates client patient."""

from types import MappingProxyType
from typing import TYPE_CHECKING, Final

import httpx
import pytest

from app.core.config import get_settings
from app.services.rates import get_exchange_rates

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from app.services.rates import ExchangeRates

PREFIX: Final = "{{ cookiecutter.__env_prefix }}RATES_"
CONNECT: Final = "1.5"
TIMEOUT: Final = "4"
ATTEMPTS: Final = "5"
BACKOFF: Final = "0.5"
SETTINGS: Final = MappingProxyType(
    {
        "CONNECT_TIMEOUT": CONNECT,
        "TIMEOUT": TIMEOUT,
        "ATTEMPTS": ATTEMPTS,
        "BACKOFF": BACKOFF,
    },
)


@pytest.fixture
async def configured(
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[ExchangeRates]:
    """Build the client from settings that are not the defaults."""
    for name, setting in SETTINGS.items():
        monkeypatch.setenv(PREFIX + name, setting)
    get_settings.cache_clear()
    get_exchange_rates.cache_clear()
    rates = get_exchange_rates()
    yield rates
    get_settings.cache_clear()
    get_exchange_rates.cache_clear()
    await rates.aclose()


@pytest.mark.anyio
async def test_the_attempts_come_from_the_settings(
    configured: ExchangeRates,
) -> None:
    """The attempts and the backoff are the ones configured."""
    assert configured.attempts == int(ATTEMPTS)
    assert configured.backoff == float(BACKOFF)


@pytest.mark.anyio
async def test_the_timeouts_come_from_the_settings(
    configured: ExchangeRates,
) -> None:
    """The connect timeout is its own, and the others share the timeout."""
    assert configured.client.timeout == httpx.Timeout(
        float(TIMEOUT),
        connect=float(CONNECT),
    )


@pytest.mark.anyio
async def test_the_default_timeouts_are_all_set() -> None:
    """No phase of a request waits for ever."""
    rates = get_exchange_rates()
    timeout = rates.client.timeout

    assert None not in {
        timeout.connect,
        timeout.read,
        timeout.write,
        timeout.pool,
    }
    get_exchange_rates.cache_clear()
    await rates.aclose()
