"""Property-based tests of the API against its own OpenAPI document.

Schemathesis reads ``/openapi.json`` and sends the app, in process, the
requests the document allows and many it forbids, against a real database.
Each response must follow the document, no request may make the service fail,
and a failure must be a problem. ``make fuzz`` spends a bigger budget.
"""

import os
from datetime import timedelta
from typing import TYPE_CHECKING, Any, Final

import pytest
import schemathesis
from hypothesis import HealthCheck, settings

from tests.modules.fuzz_steering import steer

if TYPE_CHECKING:
    from collections.abc import Iterator

    from fastapi import FastAPI

pytestmark = [pytest.mark.docker, pytest.mark.fuzz]

BUDGET_VARIABLE: Final = "FUZZ_MAX_EXAMPLES"
DEFAULT_EXAMPLES: Final = 50
DEADLINE: Final = timedelta(seconds=5)
ERROR_STATUS: Final = 400
type Request = schemathesis.Case[Any]
PROBLEM_MEDIA_TYPE: Final = "application/problem+json"


@pytest.fixture
def openapi(application: FastAPI) -> Iterator[schemathesis.BaseSchema]:
    """Read the OpenAPI document of the app on its migrated database.

    Schemathesis starts the lifespan of the app on its own event loop, so the
    engine is closed here, before the database is dropped.
    """
    document = schemathesis.openapi.from_asgi("/openapi.json", application)
    steer(document)
    yield document
    schemathesis.python.asgi.shutdown_lifespans()


@schemathesis.check
def failures_are_problems(
    ctx: schemathesis.CheckContext,  # noqa: ARG001
    response: schemathesis.Response,
    case: Request,  # noqa: ARG001
) -> None:
    """Check that every failed response is a problem, RFC 9457."""
    if response.status_code < ERROR_STATUS:
        return
    media_type = response.headers.get("content-type", [""])[0]
    assert media_type == PROBLEM_MEDIA_TYPE, media_type
    assert response.json()["status"] == response.status_code


schema = schemathesis.pytest.from_fixture("openapi")


@schema.include(path_regex="^/v1/").parametrize()
@settings(
    max_examples=int(os.environ.get(BUDGET_VARIABLE, DEFAULT_EXAMPLES)),
    deadline=DEADLINE,
    derandomize=True,
    database=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
def test_the_api_follows_its_document(case: Request) -> None:
    """Every response conforms, and no request makes the service fail."""
    case.call_and_validate(
        additional_checks=[failures_are_problems],
        excluded_checks=[schemathesis.checks.positive_data_acceptance],
    )
