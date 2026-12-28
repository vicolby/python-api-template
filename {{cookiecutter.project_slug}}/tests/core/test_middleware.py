"""Request ids."""

import re
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from loguru import logger

from app.core.config import get_settings
from tests.core.probes import REQUEST_ID_HEADER, access_records, serve

if TYPE_CHECKING:
    from tests.logs import JsonLogs

GENERATED_ID = re.compile(r"[0-9a-f]{32}")
LONGEST_ID = 128
UNSAFE_IDS = (
    b"has space",
    b"semi;colon",
    b"x" * (LONGEST_ID + 1),
    "ünïcode".encode(),
    b"",
)
HEALTH = "/health"


def test_a_request_id_is_generated_and_returned() -> None:
    """Without an X-Request-ID the response carries a fresh one."""
    served = serve()

    first = served.get(HEALTH).headers[REQUEST_ID_HEADER]
    second = served.get(HEALTH).headers[REQUEST_ID_HEADER]

    assert GENERATED_ID.fullmatch(first)
    assert first != second


def test_the_incoming_request_id_is_kept() -> None:
    """An X-Request-ID from the caller is returned unchanged."""
    response = serve().get(HEALTH, headers={REQUEST_ID_HEADER: "abc-1.X_y"})

    assert response.headers[REQUEST_ID_HEADER] == "abc-1.X_y"


@pytest.mark.parametrize("unsafe", UNSAFE_IDS)
def test_an_unsafe_request_id_is_replaced(
    json_logs: JsonLogs,
    unsafe: bytes,
) -> None:
    """A value that could forge log lines or flood them is not trusted."""
    response = serve().get(
        HEALTH, headers=[(REQUEST_ID_HEADER.encode(), unsafe)]
    )

    request_id = response.headers[REQUEST_ID_HEADER]
    assert GENERATED_ID.fullmatch(request_id)
    assert access_records(json_logs())[0]["request_id"] == request_id


def test_every_record_of_a_request_has_its_id(json_logs: JsonLogs) -> None:
    """The route's own records and the access record share the id."""
    serve().get("/things/7", headers={REQUEST_ID_HEADER: "req-7"})

    entries = [entry for entry in json_logs() if entry["logger"] != "httpx2"]

    assert len(entries) == len(access_records(entries)) + 1
    assert {entry["request_id"] for entry in entries} == {"req-7"}


def test_the_request_id_ends_with_the_request(
    json_logs: JsonLogs,
) -> None:
    """After the response, records of the process carry no request id."""
    serve().get(HEALTH)
    json_logs()

    logger.info("between requests")

    assert "request_id" not in json_logs()[0]


@pytest.mark.parametrize(
    ("debug", "accept", "content_type"),
    [
        (False, "text/plain", "text/plain"),
        (False, "text/html", "text/plain"),
        (True, "text/plain", "text/plain"),
        (True, "text/html", "text/html"),
    ],
)
def test_framework_renders_crashes(
    debug: bool,
    accept: str,
    content_type: str,
    monkeypatch: pytest.MonkeyPatch,
    json_logs: JsonLogs,
) -> None:
    """The debug setting and Accept header control framework error output."""
    monkeypatch.setenv("{{ cookiecutter.__env_prefix }}DEBUG", str(debug))
    get_settings.cache_clear()

    response = serve().get("/boom", headers={"Accept": accept})

    assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
    media_type = response.headers["content-type"].partition(";")[0]
    assert media_type == content_type
    assert REQUEST_ID_HEADER not in response.headers
    if debug:
        assert "RuntimeError" in response.text
        assert "kaboom" in response.text
    else:
        assert response.text == "Internal Server Error"
    assert access_records(json_logs())[0]["status"] == (
        HTTPStatus.INTERNAL_SERVER_ERROR
    )
