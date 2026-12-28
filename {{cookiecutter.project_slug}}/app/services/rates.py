"""The client of the exchange-rates API (Frankfurter, published by the ECB).

The only code that talks to the API: a module's service receives an
``ExchangeRates`` and asks it for a rate, and the pure arithmetic with that
rate stays in the module's ``domain.py``.
"""

import dataclasses
import functools
from decimal import Decimal
from typing import Annotated, final

import httpx2
import pydantic

from app.core.config import get_settings

BASE_CURRENCY = "USD"
LATEST_PATH = "/v1/latest"


class RatesError(Exception):
    """The base of every failure to get a rate."""


class UnknownCurrencyError(RatesError):
    """The API does not quote the currency."""


class RatesUnavailableError(RatesError):
    """The API did not answer with a usable rate."""


class _LatestRates(pydantic.BaseModel):
    """The part of the API's answer that this client reads."""

    model_config = pydantic.ConfigDict(extra="ignore", frozen=True)

    rates: dict[
        str, Annotated[Decimal, pydantic.Field(gt=0, allow_inf_nan=False)]
    ]


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class ExchangeRates:
    """Quotes the price of one US dollar in other currencies."""

    client: httpx2.AsyncClient

    async def usd_to(self, currency: str) -> Decimal:
        """Return how many units of the currency one US dollar buys.

        Raises:
            UnknownCurrencyError: the API does not quote the currency.
            RatesUnavailableError: the API failed, or answered nonsense.
        """
        code = currency.upper()
        if code == BASE_CURRENCY:
            return Decimal(1)
        try:
            response = await self.client.get(
                LATEST_PATH,
                params={"base": BASE_CURRENCY, "symbols": code},
            )
        except httpx2.HTTPError as error:
            raise RatesUnavailableError(str(error)) from error
        if response.status_code == httpx2.codes.NOT_FOUND:
            raise UnknownCurrencyError(code)
        try:
            return self._rate_in(code, response)
        except (httpx2.HTTPError, pydantic.ValidationError, KeyError) as error:
            raise RatesUnavailableError(str(error)) from error

    async def aclose(self) -> None:
        """Close the connections of the client."""
        await self.client.aclose()

    def _rate_in(self, code: str, response: httpx2.Response) -> Decimal:
        """Read the rate of the currency from the API's answer, or raise."""
        response.raise_for_status()
        return _LatestRates.model_validate_json(response.content).rates[code]


@functools.cache
def get_exchange_rates() -> ExchangeRates:
    """Return the client of the configured API, built once."""
    settings = get_settings()
    return ExchangeRates(
        httpx2.AsyncClient(
            base_url=settings.rates_url,
            timeout=settings.rates_timeout,
        ),
    )


async def close_exchange_rates() -> None:
    """Close the client, when the application shuts down."""
    if get_exchange_rates.cache_info().currsize:
        await get_exchange_rates().aclose()
    get_exchange_rates.cache_clear()
