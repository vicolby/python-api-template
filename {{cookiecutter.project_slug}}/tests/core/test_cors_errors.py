"""CORS and security headers on errors and preflights, outside the framework."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Final

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.core.browser import (
    ALLOW_ORIGIN,
    APP,
    HEALTH,
    ORIGIN,
    ORIGINS,
    OTHER,
    preflight,
)
from tests.core.probes import serve
from tests.problems import problem, read_problem

if TYPE_CHECKING:
    from collections.abc import Callable

    import httpx2

ERRORS: Final = pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/things/abc", HTTPStatus.UNPROCESSABLE_CONTENT),
        ("/nowhere", HTTPStatus.NOT_FOUND),
        ("/problems/conflict", HTTPStatus.CONFLICT),
        ("/boom", HTTPStatus.INTERNAL_SERVER_ERROR),
    ],
)
DEBUG: Final = pytest.mark.parametrize("debug", ["false", "true"])


def fetch_error(
    configure: Callable[[str, str], None],
    debug: str,
    path: str,
    origin: str,
) -> httpx2.Response:
    """Ask for a failing path from the origin, with only APP listed."""
    configure(ORIGINS, APP)
    configure("DEBUG", debug)
    return serve().get(path, headers={ORIGIN: origin})


@ERRORS
@DEBUG
def test_a_listed_origin_reads_error_responses(
    configure: Callable[[str, str], None],
    debug: str,
    path: str,
    status: HTTPStatus,
) -> None:
    """Handled and framework-rendered errors carry the origin's permission."""
    response = fetch_error(configure, debug, path, APP)

    assert response.status_code == status
    assert response.headers[ALLOW_ORIGIN] == APP
    assert response.headers["x-content-type-options"] == "nosniff"


@ERRORS
@DEBUG
def test_another_origin_reads_no_error_response(
    configure: Callable[[str, str], None],
    debug: str,
    path: str,
    status: HTTPStatus,
) -> None:
    """Errors give an origin that is not listed no permission."""
    response = fetch_error(configure, debug, path, OTHER)

    assert response.status_code == status
    assert ALLOW_ORIGIN not in response.headers
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.usefixtures("unreachable_database")
def test_a_listed_origin_reads_a_database_outage(
    configure: Callable[[str, str], None],
) -> None:
    """A real order request exposes the documented 500 problem to a browser."""
    configure(ORIGINS, APP)
    with TestClient(create_app(), raise_server_exceptions=False) as client:
        response = client.get(
            "/v1/orders/00000000-0000-0000-0000-000000000001",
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
