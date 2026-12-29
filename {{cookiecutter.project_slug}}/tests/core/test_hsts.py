"""``Strict-Transport-Security``: on by default, with a configurable age."""

from typing import TYPE_CHECKING

from tests.core.probes import serve

if TYPE_CHECKING:
    from collections.abc import Callable

HEALTH = "/health/live"
HSTS = "strict-transport-security"


def test_hsts_is_on_by_default() -> None:
    """A browser keeps to HTTPS for a year, the documented default."""
    assert serve().get(HEALTH).headers[HSTS] == "max-age=31536000"


def test_the_age_is_configurable(
    configure: Callable[[str, str], None],
) -> None:
    """The setting is the age the header gives."""
    configure("HSTS_MAX_AGE", "60")

    assert serve().get(HEALTH).headers[HSTS] == "max-age=60"


def test_hsts_may_be_turned_off(
    configure: Callable[[str, str], None],
) -> None:
    """A service never served over HTTPS sends no header."""
    configure("HSTS_ENABLED", "false")

    assert HSTS not in serve().get(HEALTH).headers
