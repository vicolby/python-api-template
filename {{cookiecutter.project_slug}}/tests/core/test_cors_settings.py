"""The settings of CORS."""

from typing import TYPE_CHECKING

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from tests.core.browser import ALLOW_ORIGIN, APP, HEALTH, ORIGIN, ORIGINS, OTHER
from tests.core.probes import serve

if TYPE_CHECKING:
    from collections.abc import Callable


def test_lists_are_read_as_comma_separated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A list is written ``a, b`` in the environment, not as JSON."""
    monkeypatch.setenv(
        "{{ cookiecutter.__env_prefix }}CORS_ALLOWED_ORIGINS",
        f"{APP}, {OTHER}:8443,",
    )

    assert Settings().cors_allowed_origins == (APP, f"{OTHER}:8443")


def test_no_origin_and_no_credentials_by_default() -> None:
    """Nothing is allowed until the settings list an origin."""
    settings = Settings()

    assert settings.cors_allowed_origins == ()
    assert settings.cors_allow_credentials is False


@pytest.mark.parametrize(
    "listed",
    [
        f"{APP}/",
        f"{APP}/path",
        "app.example.com",
        "https://*.example.com",
        "https://App.Example.com",
        "HTTPS://app.example.com",
        f"{APP}:443",
        "http://app.example.com:80",
        "https://user@app.example.com",
        f"{APP}:0443",
        f"{APP}:65536",
        f"{APP}:99999",
    ],
)
def test_a_listed_origin_must_be_an_origin(listed: str) -> None:
    """What a browser never sends as ``Origin`` would never match it.

    Browsers serialize an origin with a lowercase scheme and host, no user,
    no port when it is the scheme's default, and none above 65535 (WHATWG
    URL, origin).
    """
    with pytest.raises(ValidationError, match="is not an origin"):
        Settings(cors_allowed_origins=(listed,))


@pytest.mark.parametrize(
    "listed",
    [
        "http://localhost:3000",
        "http://127.0.0.1:8080",
        "http://[::1]:8080",
        f"{APP}:8443",
        "https://xn--caf-dma.example",
        "https://my_app.internal.example.com",
        f"{APP}:65535",
    ],
)
def test_an_origin_a_browser_sends_is_accepted(listed: str) -> None:
    """Hosts, addresses and ports other than the default are origins."""
    assert Settings(cors_allowed_origins=(listed,)).cors_allowed_origins == (
        listed,
    )


def test_credentials_are_refused_for_every_origin() -> None:
    """Any site could use the cookies of a visitor otherwise."""
    with pytest.raises(ValidationError, match="need listed origins"):
        Settings(cors_allowed_origins=("*",), cors_allow_credentials=True)


def test_every_origin_may_be_allowed(
    configure: Callable[[str, str], None],
) -> None:
    """``*`` is for a public API that takes no cookies."""
    configure(ORIGINS, "*")

    response = serve().get(HEALTH, headers={ORIGIN: OTHER})

    assert response.headers[ALLOW_ORIGIN] == "*"
