"""What the rates client's failures tell a caller over HTTP."""

from http import HTTPStatus

from app.services.rates import RatesUnavailableError, UnknownCurrencyError


def test_detail_names_the_currency_only() -> None:
    """The detail of a problem names the currency, never the API's address."""
    unknown = UnknownCurrencyError("XXX")
    unavailable = RatesUnavailableError("connect to rates.internal:443 failed")

    assert unknown.detail == "Unknown currency: XXX"
    assert unavailable.detail == "Exchange rates are unavailable"
    assert unknown.status == HTTPStatus.UNPROCESSABLE_CONTENT
    assert unavailable.status == HTTPStatus.SERVICE_UNAVAILABLE
