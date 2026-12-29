"""The access log: one record per request."""

from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest

from tests.core.probes import REQUEST_ID_HEADER, serve
from tests.logs import access_record, access_records

if TYPE_CHECKING:
    from tests.logs import JsonLogs

CRASH_ID = "req-boom"
SECRETS = ("secret-body", "Bearer secret-token", "session=secret", "q-secret")


def test_one_record_is_logged_per_request(json_logs: JsonLogs) -> None:
    """It has the method, the route template, the status and the duration."""
    serve().get("/things/42", headers={REQUEST_ID_HEADER: "req-42"})

    record = access_record(json_logs())

    assert record["message"] == "GET /things/{thing_id} 200"
    assert (record["method"], record["route"]) == ("GET", "/things/{thing_id}")
    assert record["status"] == HTTPStatus.OK
    assert record["duration_ms"] >= 0


def test_the_route_names_the_version_it_is_under(
    json_logs: JsonLogs,
) -> None:
    """A router included under ``/v1`` is logged with the prefix."""
    serve().get("/v1/things/42")

    record = access_record(json_logs())

    assert record["message"] == "GET /v1/things/{thing_id} 200"
    assert record["route"] == "/v1/things/{thing_id}"


def test_an_unmatched_path_is_not_logged(json_logs: JsonLogs) -> None:
    """A path that matches no route may hold anything, so it stays out."""
    response = serve().get("/no/such/secret-path")

    record = access_record(json_logs())

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert record["message"] == "GET - 404"
    assert record["route"] is None
    assert "secret-path" not in str(record)


def test_bodies_and_headers_are_not_logged(json_logs: JsonLogs) -> None:
    """Nothing the caller sent in a body, header or query is logged."""
    serve().post(
        "/echo?token=q-secret",
        content=SECRETS[0],
        headers={"Authorization": SECRETS[1], "Cookie": SECRETS[2]},
    )

    logged = str(access_records(json_logs()))

    assert "POST /echo" in logged
    assert all(secret not in logged for secret in SECRETS)


def test_a_crash_is_answered_and_logged(json_logs: JsonLogs) -> None:
    """The framework answers 500, and the access record names the request."""
    response = serve().get("/boom", headers={REQUEST_ID_HEADER: CRASH_ID})

    record = access_record(json_logs())

    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    assert REQUEST_ID_HEADER not in response.headers
    assert response.json()["title"] == "Internal Server Error"
    assert record["status"] == HTTPStatus.INTERNAL_SERVER_ERROR
    assert record["request_id"] == CRASH_ID


@pytest.mark.parametrize(
    ("path", "expected"),
    [("/boom", HTTPStatus.INTERNAL_SERVER_ERROR), ("/stream", HTTPStatus.OK)],
)
def test_a_crash_traceback_names_the_request(
    json_logs: JsonLogs,
    path: str,
    expected: HTTPStatus,
) -> None:
    """The traceback is one record, with the request id and no variables."""
    serve().get(path, headers={REQUEST_ID_HEADER: CRASH_ID})

    entries = json_logs()
    failure = next(entry for entry in entries if "exception" in entry)

    assert failure["request_id"] == CRASH_ID
    assert "RuntimeError: kaboom" in failure["exception"]
    assert access_record(entries)["status"] == expected
