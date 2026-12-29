"""Secret settings stay out of reprs and dumps, and are read on request."""

from typing import Final

import pytest

from app.core.config import Settings
from app.core.telemetry import otlp_headers
from tests.core.secrets import DB_LOGIN, HEADERS, KEY, OTLP_AUTH, leaked

MASKED: Final = "**********"
MALFORMED: Final = (f"no-separator-{OTLP_AUTH}", f"={OTLP_AUTH}")


@pytest.fixture
def secret_settings() -> Settings:
    """Build settings in which every secret has a value to look for."""
    return Settings(
        database_url=f"postgresql+psycopg://app:{DB_LOGIN}@db.internal/app",  # type: ignore[arg-type]
        rates_api_key=KEY,  # type: ignore[arg-type]
        otel_headers=HEADERS,  # type: ignore[arg-type]
    )


def test_repr_and_str_hide_every_secret(secret_settings: Settings) -> None:
    """Printing the settings, as a debugging log would, shows no secret."""
    assert leaked(repr(secret_settings)) == []
    assert leaked(str(secret_settings)) == []
    assert MASKED in repr(secret_settings)


def test_dumps_hide_every_secret(secret_settings: Settings) -> None:
    """Python and JSON dumps keep the secrets masked."""
    as_json = secret_settings.model_dump(mode="json")

    assert leaked(secret_settings.model_dump()) == []
    assert leaked(secret_settings.model_dump_json()) == []
    assert as_json["database_url"] == MASKED
    assert as_json["rates_api_key"] == MASKED
    assert as_json["otel_headers"] == MASKED


def test_secrets_are_revealed_only_on_request(
    secret_settings: Settings,
) -> None:
    """``get_secret_value`` is how the code that needs one reads it."""
    assert secret_settings.rates_api_key is not None
    assert secret_settings.rates_api_key.get_secret_value() == KEY
    assert DB_LOGIN in secret_settings.database_url.get_secret_value()


def test_optional_secrets_are_unset_by_default() -> None:
    """A service with no key or headers sends none."""
    settings = Settings()

    assert settings.rates_api_key is None
    assert settings.otel_headers is None
    assert otlp_headers(settings) is None


def test_otlp_headers_are_read_from_the_secret(
    secret_settings: Settings,
) -> None:
    """The exporters get the headers, with their values decoded."""
    assert otlp_headers(secret_settings) == {
        "authorization": f"Bearer {OTLP_AUTH}",
        "x-team": "blue",
    }


@pytest.mark.parametrize("raw", MALFORMED)
def test_malformed_headers_never_show_the_value(raw: str) -> None:
    """The error says what is wrong, never what was written."""
    with pytest.raises(ValueError, match="name=value") as refused:
        otlp_headers(Settings(otel_headers=raw))  # type: ignore[arg-type]

    assert leaked(refused.value) == []
