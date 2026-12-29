"""CORS: off until origins are listed, then as listed."""

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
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
from tests.problems import PROBLEM, problem, read_problem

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
    """The origin is allowed, and the request id may be read."""
    configure(ORIGINS, APP)

    response = serve().get(HEALTH, headers={ORIGIN: APP})

    assert response.headers[ALLOW_ORIGIN] == APP
    assert response.headers["access-control-expose-headers"] == "X-Request-ID"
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


@pytest.mark.parametrize("debug", ["false", "true"])
@pytest.mark.parametrize("origin", [APP, OTHER])
@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/things/abc", HTTPStatus.UNPROCESSABLE_CONTENT),
        ("/nowhere", HTTPStatus.NOT_FOUND),
        ("/problems/conflict", HTTPStatus.CONFLICT),
        ("/boom", HTTPStatus.INTERNAL_SERVER_ERROR),
    ],
)
def test_error_responses_follow_the_origin_policy(
    configure: Callable[[str, str], None],
    debug: str,
    origin: str,
    path: str,
    status: HTTPStatus,
) -> None:
    """The origin allowlist applies to handled and framework-rendered errors."""
    configure(ORIGINS, APP)
    configure("DEBUG", debug)

    response = serve().get(path, headers={ORIGIN: origin})

    assert response.status_code == status
    assert response.headers.get(ALLOW_ORIGIN) == (
        APP if origin == APP else None
    )
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.usefixtures("unreachable_database")
def test_a_listed_origin_reads_a_database_outage(
    configure: Callable[[str, str], None],
) -> None:
    """A real order request exposes the documented 500 problem to a browser."""
    configure(ORIGINS, APP)
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        response = client.get(
            "/orders/00000000-0000-0000-0000-000000000001",
            headers={ORIGIN: APP},
        )

    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    assert response.headers[ALLOW_ORIGIN] == APP
    assert read_problem(response) == problem(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        "The service failed to handle the request.",
    )


@pytest.mark.parametrize(
    ("origin", "status"),
    [(APP, HTTPStatus.OK), (OTHER, HTTPStatus.BAD_REQUEST)],
)
def test_preflights_carry_security_headers(
    configure: Callable[[str, str], None],
    origin: str,
    status: HTTPStatus,
) -> None:
    """Both allowed and refused preflights carry the documented safeguards."""
    configure(ORIGINS, APP)

    response = serve().options(HEALTH, headers=preflight(origin))

    assert response.status_code == status
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
