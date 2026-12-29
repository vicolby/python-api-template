"""Settings."""

from typing import TYPE_CHECKING

from app.core.config import Settings

if TYPE_CHECKING:
    import pytest


def test_settings_read_prefixed_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A prefixed environment variable overrides the default."""
    monkeypatch.setenv("MY_SERVICE_APP_NAME", "Renamed")

    assert Settings().app_name == "Renamed"
