"""Where the routes are served: the API under ``/v1``, health unversioned."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Final

import pytest

from app.routes import API_V1_PREFIX
from tests.problems import PROBLEM, problem

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

ORDER_ID = "00000000-0000-4000-8000-000000000000"
HEALTH_PATHS: Final = ("/health/live", "/health/ready")
V1_PATHS: Final = (
    "/v1/orders",
    "/v1/orders/{order_id}",
    "/v1/orders/{order_id}/status",
)
GET = "GET"


def test_the_version_is_v1() -> None:
    """The prefix is the one the docs show."""
    assert API_V1_PREFIX == "/v1"


def test_the_docs_show_orders_under_v1(client: TestClient) -> None:
    """Every operation of the orders is under ``/v1``; health is not."""
    paths = sorted(client.get("/openapi.json").json()["paths"])

    assert paths == sorted((*HEALTH_PATHS, *V1_PATHS))


@pytest.mark.parametrize(
    ("method", "path"),
    [
        (GET, "/orders"),
        ("POST", "/orders"),
        (GET, f"/orders/{ORDER_ID}"),
        ("PUT", f"/orders/{ORDER_ID}/status"),
        (GET, "/v1/health/live"),
        (GET, "/v2/orders"),
    ],
)
def test_an_unversioned_path_is_not_found(
    client: TestClient,
    method: str,
    path: str,
) -> None:
    """Nothing answers the unversioned orders, or health under a version."""
    response = client.request(method, path)

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.headers["content-type"] == PROBLEM
    assert response.json() == problem(HTTPStatus.NOT_FOUND)


def test_the_liveness_probe_stays_at_the_root(client: TestClient) -> None:
    """A platform probes ``/health/live``, whatever the API's version."""
    assert client.get("/health/live").json() == {"status": "ok"}
