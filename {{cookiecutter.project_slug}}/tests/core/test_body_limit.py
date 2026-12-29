"""The limit on the size of a request body."""

from http import HTTPStatus
from typing import TYPE_CHECKING

from tests.core.bodies import JSON, LIMIT, chunks, note, oversized
from tests.core.probes import REQUEST_ID_HEADER, serve
from tests.problems import problem, read_problem

if TYPE_CHECKING:
    from collections.abc import Callable

DETAIL = "The request body must not be larger than 100 bytes."
TOO_LARGE = problem(HTTPStatus.CONTENT_TOO_LARGE, DETAIL)
MAX_BODY_BYTES = "MAX_BODY_BYTES"
MEBIBYTE = 1_048_576


def test_a_body_within_the_limit_is_served(
    configure: Callable[[str, str], None],
) -> None:
    """A body of exactly the limit is not too large."""
    configure(MAX_BODY_BYTES, str(LIMIT))

    response = serve().post("/notes", content=note(LIMIT), headers=JSON)

    assert response.status_code == HTTPStatus.OK


def test_a_declared_length_over_the_limit(
    configure: Callable[[str, str], None],
) -> None:
    """The body is not read: its declared length says enough."""
    configure(MAX_BODY_BYTES, str(LIMIT))

    response = serve().post("/echo", content=oversized(LIMIT))

    assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE
    assert read_problem(response) == TOO_LARGE


def test_a_body_past_the_limit_is_refused_as_read(
    configure: Callable[[str, str], None],
) -> None:
    """A body with no declared length is counted as it arrives."""
    configure(MAX_BODY_BYTES, str(LIMIT))

    response = serve().post(
        "/notes",
        content=chunks(note(LIMIT + 1)),
        headers=JSON,
    )

    assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE
    assert read_problem(response) == TOO_LARGE


def test_chunks_within_the_limit_are_served(
    configure: Callable[[str, str], None],
) -> None:
    """Chunks that add up to the limit, and not over it, pass."""
    configure(MAX_BODY_BYTES, str(LIMIT))

    response = serve().post(
        "/notes",
        content=chunks(note(LIMIT)),
        headers=JSON,
    )

    assert response.status_code == HTTPStatus.OK


def test_the_default_limit_is_one_mebibyte() -> None:
    """A body of a mebibyte and a byte is refused without a setting."""
    response = serve().post("/echo", content=oversized(MEBIBYTE))

    assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE
    assert str(MEBIBYTE) in read_problem(response)["detail"]


def test_a_refusal_has_the_headers_of_a_response(
    configure: Callable[[str, str], None],
) -> None:
    """The request id, the security headers and CORS wrap the 413."""
    configure(MAX_BODY_BYTES, str(LIMIT))
    configure("CORS_ALLOWED_ORIGINS", "https://app.example.com")

    response = serve().post(
        "/echo",
        content=oversized(LIMIT),
        headers={"Origin": "https://app.example.com", REQUEST_ID_HEADER: "r1"},
    )

    assert response.status_code == HTTPStatus.CONTENT_TOO_LARGE
    assert response.headers[REQUEST_ID_HEADER] == "r1"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["access-control-allow-origin"] == (
        "https://app.example.com"
    )
