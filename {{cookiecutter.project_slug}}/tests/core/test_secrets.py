"""Secret settings stay out of reprs and dumps, and are read on request."""

from typing import Final

import pytest

from app.core.config import Settings
from tests.core.secrets import DB_LOGIN, leaked

MASKED: Final = "**********"


@pytest.fixture
def secret_settings() -> Settings:
    """Build settings whose database URL holds a password to look for."""
    return Settings(
        database_url=f"postgresql+psycopg://app:{DB_LOGIN}@db.internal/app",  # type: ignore[arg-type]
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


def test_secrets_are_revealed_only_on_request(
    secret_settings: Settings,
) -> None:
    """``get_secret_value`` is how the code that needs one reads it."""
    assert DB_LOGIN in secret_settings.database_url.get_secret_value()
