"""``Strict-Transport-Security``: on outside the local environments."""

from typing import TYPE_CHECKING

import pytest

from app.core.config import Settings
from tests.core.probes import serve

if TYPE_CHECKING:
    from collections.abc import Callable

HEALTH = "/health/live"
HSTS = "strict-transport-security"
ENVIRONMENT = "ENVIRONMENT"
ENABLED = "HSTS_ENABLED"
PRODUCTION = "production"


def test_hsts_is_off_in_a_local_environment() -> None:
    """The default environment is development, served over plain HTTP."""
    assert HSTS not in serve().get(HEALTH).headers


@pytest.mark.parametrize("environment", [PRODUCTION, "staging"])
def test_hsts_is_on_elsewhere(
    environment: str,
    configure: Callable[[str, str], None],
) -> None:
    """Any other environment is served over HTTPS."""
    configure(ENVIRONMENT, environment)

    assert serve().get(HEALTH).headers[HSTS] == "max-age=31536000"


def test_hsts_may_be_forced_on(
    configure: Callable[[str, str], None],
) -> None:
    """The setting wins over the environment, and sets the age."""
    configure(ENABLED, "true")
    configure("HSTS_MAX_AGE", "60")

    assert serve().get(HEALTH).headers[HSTS] == "max-age=60"


def test_hsts_may_be_forced_off(
    configure: Callable[[str, str], None],
) -> None:
    """A service behind plain HTTP in production can turn it off."""
    configure(ENVIRONMENT, PRODUCTION)
    configure(ENABLED, "false")

    assert HSTS not in serve().get(HEALTH).headers


@pytest.mark.parametrize(
    ("environment", "enabled", "active"),
    [
        ("development", None, False),
        ("Local", None, False),
        ("test", None, False),
        (PRODUCTION, None, True),
        (PRODUCTION, False, False),
        ("development", True, True),
    ],
)
def test_the_environment_decides_unless_set(
    environment: str,
    enabled: bool | None,  # noqa: FBT001
    active: bool,  # noqa: FBT001
) -> None:
    """Unset, HSTS is on outside the local environments."""
    settings = Settings(environment=environment, hsts_enabled=enabled)

    assert settings.hsts_active is active
