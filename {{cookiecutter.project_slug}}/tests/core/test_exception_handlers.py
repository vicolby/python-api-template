"""Every failure of the API is answered as a problem, RFC 9457."""

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from tests.core.probes import serve
from tests.problems import problem, read_problem

if TYPE_CHECKING:
    from tests.logs import JsonLogs


@pytest.mark.parametrize(
    ("path", "status", "detail"),
    [
        ("/problems/not-found", HTTPStatus.NOT_FOUND, "No thing 7"),
        ("/problems/conflict", HTTPStatus.CONFLICT, "The thing is closed"),
        (
            "/problems/unprocessable",
            HTTPStatus.UNPROCESSABLE_CONTENT,
            "The thing is odd",
        ),
        ("/problems/bad-gateway", HTTPStatus.BAD_GATEWAY, "Backend is down"),
    ],
)
def test_a_service_failure_is_a_problem(
    path: str,
    status: HTTPStatus,
    detail: str,
) -> None:
    """Each kind of failure has its status, its title and its message."""
    response = serve().get(path)

    assert response.status_code == status
    assert read_problem(response) == problem(status, detail)


def test_a_server_failure_is_logged_by_type(json_logs: JsonLogs) -> None:
    """A 5xx names its type and its cause's, never what either said."""
    serve().get("/problems/bad-gateway")

    logged = json_logs()

    warning = next(entry for entry in logged if entry["level"] == "WARNING")
    assert warning["message"] == "BadGatewayError answered a problem"
    assert warning["cause"] == "ConnectionError"
    assert "db.internal" not in str(logged)


def test_a_failure_without_a_cause_logs_none(
    json_logs: JsonLogs,
) -> None:
    """A 5xx raised on its own has no cause in its record."""
    serve().get("/problems/unavailable")

    logged = json_logs()

    warning = next(entry for entry in logged if entry["level"] == "WARNING")
    assert warning["message"] == "UnavailableError answered a problem"
    assert "cause" not in warning


def test_an_unknown_path_is_a_problem() -> None:
    """The framework's own 404 has no other shape."""
    response = serve().get("/nowhere")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert read_problem(response) == problem(HTTPStatus.NOT_FOUND)


def test_a_wrong_method_keeps_its_headers() -> None:
    """The headers of the framework's error, such as Allow, are kept."""
    response = serve().get("/echo")

    assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED
    assert response.headers["allow"] == "POST"
    assert read_problem(response) == problem(HTTPStatus.METHOD_NOT_ALLOWED)


def test_a_crash_tells_nothing_of_itself() -> None:
    """A crash is a generic 500: no exception name, message or trace."""
    response = serve().get("/boom")

    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    assert read_problem(response) == problem(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        "The service failed to handle the request.",
    )
    assert "kaboom" not in response.text
    assert "RuntimeError" not in response.text
