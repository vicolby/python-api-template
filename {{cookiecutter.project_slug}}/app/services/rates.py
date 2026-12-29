"""The client of the Frankfurter exchange-rates API.

The only code that talks to the API: a module's service receives an
``ExchangeRates`` and asks it for a rate, and the pure arithmetic with that
rate stays in the module's ``domain.py``.

A request that fails for a reason that may pass is made again, as
``app/services/retry.py`` says; when the API stays down the client raises
``RatesUnavailableError``, which the handlers answer as a 503.
"""

import asyncio
import dataclasses
import functools
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, final, override

import httpx
import pydantic

from app.core.config import get_settings
from app.core.exceptions import UnavailableError, UnprocessableError
from app.services import retry

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

BASE_CURRENCY = "USD"
LATEST_PATH = "/v1/latest"


class RatesError(Exception):
    """The base of every failure to get a rate."""


class UnknownCurrencyError(RatesError, UnprocessableError):
    """The API does not quote the currency."""

    @property
    @override
    def detail(self) -> str:
        """Name the currency the caller sent."""
        return f"Unknown currency: {self}"


class RatesUnavailableError(RatesError, UnavailableError):
    """The API did not answer with a usable rate, after every attempt."""

    @property
    @override
    def detail(self) -> str:
        """Say nothing of why: the message may name the API's address."""
        return "Exchange rates are unavailable"


class _LatestRates(pydantic.BaseModel):
    """The part of the API's answer that this client reads."""

    model_config = pydantic.ConfigDict(extra="ignore", frozen=True)

    rates: dict[
        str, Annotated[Decimal, pydantic.Field(gt=0, allow_inf_nan=False)]
    ]


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class ExchangeRates:
    """Quotes the price of one US dollar in other currencies.

    Retry policy is defined by ``app.services.retry.retrying``. ``sleep``
    is how the client waits between attempts.
    """

    client: httpx.AsyncClient
    attempts: int = retry.DEFAULT_ATTEMPTS
    backoff: float = retry.DEFAULT_BACKOFF
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep

    async def usd_to(self, currency: str) -> Decimal:
        """Return how many units of the currency one US dollar buys.

        Raises:
            UnknownCurrencyError: the API does not quote the currency.
            RatesUnavailableError: the API kept failing, or answered nonsense.
        """
        if currency == BASE_CURRENCY:
            return Decimal(1)
        try:
            response = await self._ask(currency)
        except httpx.HTTPError as error:
            raise RatesUnavailableError(str(error)) from error
        if response.status_code == httpx.codes.NOT_FOUND:
            raise UnknownCurrencyError(currency)
        try:
            return self._rate_in(currency, response)
        except (httpx.HTTPError, pydantic.ValidationError, KeyError) as error:
            raise RatesUnavailableError(str(error)) from error

    async def aclose(self) -> None:
        """Close the connections of the client."""
        await self.client.aclose()

    async def _ask(self, currency: str) -> httpx.Response:
        """Ask the API for the rate, again while the failure is transient."""
        retrying = retry.retrying(
            attempts=self.attempts,
            backoff=self.backoff,
            sleep=self.sleep,
        )
        return await retrying(self._get, currency)

    async def _get(self, currency: str) -> httpx.Response:
        """Make one attempt: a 5xx answer is raised, so as to be retried."""
        response = await self.client.get(
            LATEST_PATH,
            params={"base": BASE_CURRENCY, "symbols": currency},
        )
        if response.is_server_error:
            response.raise_for_status()
        return response

    def _rate_in(self, code: str, response: httpx.Response) -> Decimal:
        """Read the rate of the currency from the API's answer, or raise."""
        response.raise_for_status()
        return _LatestRates.model_validate_json(response.content).rates[code]


def bearer_headers(key: pydantic.SecretStr | None) -> dict[str, str]:
    """Authorize requests with the API key, when there is one."""
    if key is None:
        return {}
    return {"Authorization": f"Bearer {key.get_secret_value()}"}


@functools.cache
def get_exchange_rates() -> ExchangeRates:
    """Return the client of the configured API, built once."""
    settings = get_settings()
    return ExchangeRates(
        httpx.AsyncClient(
            base_url=settings.rates_url,
            headers=bearer_headers(settings.rates_api_key),
            timeout=httpx.Timeout(
                settings.rates_timeout,
                connect=settings.rates_connect_timeout,
            ),
        ),
        attempts=settings.rates_attempts,
        backoff=settings.rates_backoff,
    )


async def close_exchange_rates() -> None:
    """Close the client, when the application shuts down."""
    if get_exchange_rates.cache_info().currsize:
        await get_exchange_rates().aclose()
    get_exchange_rates.cache_clear()
