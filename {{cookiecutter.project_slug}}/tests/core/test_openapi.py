"""The OpenAPI document describes the one error format."""

from typing import TYPE_CHECKING, Any

import pytest

from app.main import create_app
from tests.problems import PROBLEM

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

REFERENCE = "#/components/schemas/Problem"
INVALID = "422"


@pytest.fixture
def document(client: TestClient) -> dict[str, Any]:
    """Give the OpenAPI document of the app, as it is served."""
    served: dict[str, Any] = client.get("/openapi.json").json()
    return served


def test_a_failed_route_is_a_problem(
    document: dict[str, Any],
) -> None:
    """The responses of a route that name a failure show the problem."""
    responses = document["paths"]["/orders/{order_id}"]["get"]["responses"]

    assert responses["404"]["content"] == {
        PROBLEM: {"schema": {"$ref": REFERENCE}},
    }


def test_a_failed_validation_is_a_problem_too(
    document: dict[str, Any],
) -> None:
    """The 422 FastAPI adds is the problem, not its own error schema."""
    responses = document["paths"]["/orders"]["post"]["responses"]

    assert responses[INVALID]["content"] == {
        PROBLEM: {"schema": {"$ref": REFERENCE}},
    }
    assert "HTTPValidationError" not in document["components"]["schemas"]


def test_the_problem_schema_is_in_the_document(
    document: dict[str, Any],
) -> None:
    """The reference resolves, with the fields of a validation error."""
    schemas = document["components"]["schemas"]

    assert set(schemas["Problem"]["properties"]) == {
        "type",
        "title",
        "status",
        "detail",
        "errors",
    }
    assert set(schemas["FieldProblem"]["properties"]) == {
        "loc",
        "msg",
        "type",
    }


def test_the_document_is_built_once() -> None:
    """Asking again gives the same document, described once."""
    application = create_app()

    assert application.openapi() is application.openapi()
