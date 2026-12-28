"""What a failed request answers: a problem, RFC 9457."""

from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from http import HTTPStatus

    import httpx2

PROBLEM: Final = "application/problem+json"


def problem(status: HTTPStatus, detail: str | None = None) -> dict[str, Any]:
    """Describe the body the API answers with, for the status and detail."""
    body: dict[str, Any] = {
        "type": "about:blank",
        "title": status.phrase,
        "status": status,
    }
    if detail is not None:
        body["detail"] = detail
    return body


def read_problem(response: httpx2.Response) -> dict[str, Any]:
    """Check that the response is a problem, and give its body."""
    assert response.headers["content-type"] == PROBLEM
    body: dict[str, Any] = response.json()
    return body
