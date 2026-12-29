"""CORS: off until origins are listed, then as listed."""

from http import HTTPStatus
from typing import TYPE_CHECKING

from tests.core.browser import (
    ALLOW_CREDENTIALS,
    ALLOW_ORIGIN,
    APP,
    HEALTH,
    ORIGIN,
    ORIGINS,
    OTHER,
    preflight,
)
from tests.core.probes import serve
from tests.problems import PROBLEM

if TYPE_CHECKING:
    from collections.abc import Callable

ALLOW_METHODS = "access-control-allow-methods"
ALLOW_HEADERS = "access-control-allow-headers"


def test_cors_is_off_by_default() -> None:
    """With no origin listed, a page of another origin gets no permission."""
    served = serve()

    simple = served.get(HEALTH, headers={ORIGIN: APP})
    asked = served.options(HEALTH, headers=preflight())

    assert ALLOW_ORIGIN not in simple.headers
    assert asked.status_code == HTTPStatus.METHOD_NOT_ALLOWED
    assert asked.headers["content-type"] == PROBLEM
    assert ALLOW_ORIGIN not in asked.headers


def test_a_listed_origin_may_preflight(
    configure: Callable[[str, str], None],
) -> None:
    """The answer names the origin, the methods, the headers and the age."""
    configure(ORIGINS, f"{APP},{OTHER}")

    response = serve().options(HEALTH, headers=preflight())

    allowed = set(response.headers[ALLOW_HEADERS].lower().split(", "))
    assert response.status_code == HTTPStatus.OK
    assert response.headers[ALLOW_ORIGIN] == APP
    assert response.headers[ALLOW_METHODS] == "GET, POST, PUT, PATCH, DELETE"
    assert {"authorization", "content-type", "x-request-id"} <= allowed
    assert response.headers["access-control-max-age"] == "600"


def test_another_origin_may_not_preflight(
    configure: Callable[[str, str], None],
) -> None:
    """An origin that is not listed gets no permission."""
    configure(ORIGINS, APP)

    response = serve().options(HEALTH, headers=preflight(OTHER))

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert ALLOW_ORIGIN not in response.headers


def test_a_method_not_listed_may_not_preflight(
    configure: Callable[[str, str], None],
) -> None:
    """The methods are the listed ones."""
    configure(ORIGINS, APP)
    configure("CORS_ALLOWED_METHODS", "GET")

    response = serve().options(HEALTH, headers=preflight(method="DELETE"))

    assert response.status_code == HTTPStatus.BAD_REQUEST


def test_a_listed_origin_reads_the_response(
    configure: Callable[[str, str], None],
) -> None:
    """The origin is allowed, and the request id and the wait may be read."""
    configure(ORIGINS, APP)

    response = serve().get(HEALTH, headers={ORIGIN: APP})

    assert response.headers[ALLOW_ORIGIN] == APP
    exposed = response.headers["access-control-expose-headers"]
    assert exposed == "X-Request-ID, Retry-After"
    assert response.headers["vary"] == ORIGIN


def test_another_origin_gets_no_permission(
    configure: Callable[[str, str], None],
) -> None:
    """The browser is left to refuse a page that is not listed."""
    configure(ORIGINS, APP)

    response = serve().get(HEALTH, headers={ORIGIN: OTHER})

    assert response.status_code == HTTPStatus.OK
    assert ALLOW_ORIGIN not in response.headers


def test_credentials_follow_the_setting(
    configure: Callable[[str, str], None],
) -> None:
    """Cookies and authorization are off, until the settings turn them on."""
    configure(ORIGINS, APP)
    off = serve().options(HEALTH, headers=preflight())

    configure("CORS_ALLOW_CREDENTIALS", "true")
    on = serve().options(HEALTH, headers=preflight())

    assert ALLOW_CREDENTIALS not in off.headers
    assert on.headers[ALLOW_CREDENTIALS] == "true"
