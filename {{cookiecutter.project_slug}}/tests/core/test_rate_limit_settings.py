"""The settings of the rate limit: their defaults and their bounds."""

from typing import TYPE_CHECKING, Final

import pytest
from pydantic import ValidationError

from app.core.config import Settings

if TYPE_CHECKING:
    from collections.abc import Callable

DEFAULT_REQUESTS: Final = 100
DEFAULT_WINDOW: Final = 60
DEFAULT_CLIENTS: Final = 10_000


def test_the_defaults_are_off_and_generous() -> None:
    """The limit is opt in, since behind a proxy it needs the header."""
    settings = Settings()

    assert not settings.rate_limit_enabled
    assert settings.rate_limit_requests == DEFAULT_REQUESTS
    assert settings.rate_limit_window == DEFAULT_WINDOW
    assert settings.rate_limit_proxy_header is None
    assert settings.rate_limit_max_clients == DEFAULT_CLIENTS


@pytest.mark.parametrize(
    "name",
    ["RATE_LIMIT_REQUESTS", "RATE_LIMIT_WINDOW", "RATE_LIMIT_MAX_CLIENTS"],
)
@pytest.mark.parametrize("count", ["0", "-1"])
def test_a_count_below_one_is_refused(
    configure: Callable[[str, str], None],
    name: str,
    count: str,
) -> None:
    """A limit of nothing would refuse every request."""
    configure(name, count)

    with pytest.raises(ValidationError):
        Settings()
