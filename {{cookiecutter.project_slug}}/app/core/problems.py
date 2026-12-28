"""Problem details, RFC 9457: how every failed request is answered.

The body of a failure is a ``Problem`` (see ``app/core/schemas.py``), sent as
``application/problem+json``. ``app/core/exception_handlers.py`` answers
every failure of the service this way, so a route only raises.
"""

from http import HTTPStatus
from typing import Any, Final

from starlette.responses import JSONResponse

from app.core.schemas import FieldProblem, Problem

PROBLEM_MEDIA_TYPE: Final = "application/problem+json"
PROBLEM_REF: Final = "#/components/schemas/Problem"


class ProblemResponse(JSONResponse):
    """A response with a problem as its body."""

    media_type = PROBLEM_MEDIA_TYPE


def phrase(status: int) -> str:
    """Name an HTTP status, as the title of its problems."""
    try:
        return HTTPStatus(status).phrase
    except ValueError:
        return "Error"


def problem_response(
    status: int,
    *,
    detail: str | None = None,
    errors: list[FieldProblem] | None = None,
    headers: dict[str, str] | None = None,
) -> ProblemResponse:
    """Answer with a problem of the status."""
    problem = Problem(
        title=phrase(status),
        status=status,
        detail=detail,
        errors=errors,
    )
    return ProblemResponse(
        problem.model_dump(mode="json", exclude_none=True),
        status_code=status,
        headers=headers,
    )


def problem_docs(description: str) -> dict[str, Any]:
    """Describe a failed response of a route in the OpenAPI document.

    The model puts the schema of ``Problem`` in the document, and the content
    names the media type the response is sent as.
    """
    return {
        "model": Problem,
        "description": description,
        "content": {PROBLEM_MEDIA_TYPE: {"schema": {"$ref": PROBLEM_REF}}},
    }
