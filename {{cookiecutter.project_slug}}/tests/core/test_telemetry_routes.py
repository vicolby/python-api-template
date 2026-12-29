"""The template of a route, with the prefixes it was included under."""

from typing import Final

import pytest
from fastapi import APIRouter, FastAPI, Request
from fastapi.testclient import TestClient

from app.core.telemetry import route_template

CURRENT: Final = "/v1/orders/{order_id}"
TEMPLATE: Final = "template"


def template_of(request: Request) -> dict[str, str | None]:
    """Answer the template of the route that matched the request."""
    return {TEMPLATE: route_template(request.scope)}


def build_app() -> FastAPI:
    """Serve routes that tell their template, one under two prefixes."""
    orders = APIRouter(prefix="/orders")
    orders.add_api_route("/{order_id}", template_of)
    versioned = APIRouter(prefix="/v1")
    versioned.include_router(orders)
    root = APIRouter()
    root.include_router(versioned)
    application = FastAPI()
    application.include_router(root)
    application.add_api_route("/plain/{thing_id}", template_of)
    return application


@pytest.fixture
def client() -> TestClient:
    """Serve the app of the routes."""
    return TestClient(build_app())


def test_an_included_route_has_its_prefixes(
    client: TestClient,
) -> None:
    """The template names the version, and the id stays a placeholder."""
    assert client.get("/v1/orders/42").json() == {TEMPLATE: CURRENT}


def test_a_route_of_the_app_has_its_own_path(client: TestClient) -> None:
    """A route that no router was included under is its declared path."""
    assert client.get("/plain/7").json() == {TEMPLATE: "/plain/{thing_id}"}


def test_no_route_has_no_template() -> None:
    """A scope that matched nothing has nothing to name."""
    assert route_template({"type": "http"}) is None
