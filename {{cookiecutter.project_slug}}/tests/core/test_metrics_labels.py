"""The labels of the request metrics: the route, never the path."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Final

import pytest

from app.core.metrics import DURATION, REQUESTS
from tests.core.measured import Measured, labels_of

if TYPE_CHECKING:
    from collections.abc import Iterator

GET: Final = "GET"
THING: Final = "/things/{thing_id}"
LABELS: Final = frozenset(
    ("http.request.method", "http.response.status_code", "http.route"),
)
SECRETS: Final = ("424242", "secret-query", "secret-path", "testserver")


@pytest.fixture
def measured() -> Iterator[Measured]:
    """Serve the measured app, and stop its provider afterwards."""
    app = Measured()
    with app.client:
        yield app
    app.provider.shutdown()


def test_requests_are_counted_by_route_template(measured: Measured) -> None:
    """Three things are one route, whatever their ids."""
    for thing in (1, 2, 3):
        measured.client.get(f"/things/{thing}")
    measured.client.get("/health/live")

    assert measured.counts() == {
        (GET, THING, HTTPStatus.OK): 3,
        (GET, "/health/live", HTTPStatus.OK): 1,
    }


def test_the_route_label_names_the_version(measured: Measured) -> None:
    """A router included under ``/v1`` is labelled with the prefix."""
    measured.client.get("/v1/things/1")

    assert measured.counts() == {
        (GET, "/v1/things/{thing_id}", HTTPStatus.OK): 1,
    }


def test_labels_hold_no_path_and_no_id(measured: Measured) -> None:
    """Raw paths, ids, queries and hosts never become labels."""
    measured.client.get("/things/424242?token=secret-query")
    measured.client.get("/no/such/secret-path")

    points = measured.points(REQUESTS) + measured.points(DURATION)
    labels = [labels_of(point) for point in points]

    assert all(set(found) <= LABELS for found in labels)
    assert all(secret not in str(labels) for secret in SECRETS)


def test_an_unmatched_path_has_no_route(measured: Measured) -> None:
    """Every unknown path is the same series, so none can flood the metrics."""
    for path in ("/a", "/b/1", "/c/2/3"):
        measured.client.get(path)

    assert measured.counts() == {(GET, None, HTTPStatus.NOT_FOUND): 3}


def test_a_made_up_method_is_one_method(measured: Measured) -> None:
    """A caller cannot make a series of its own with a made up method."""
    for method in ("FOO", "BAR"):
        measured.client.request(method, "/things/1")

    assert measured.counts() == {
        ("_OTHER", THING, HTTPStatus.METHOD_NOT_ALLOWED): 2,
    }


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/boom", HTTPStatus.INTERNAL_SERVER_ERROR),
        ("/stream", HTTPStatus.OK),
        ("/problems/unavailable", HTTPStatus.SERVICE_UNAVAILABLE),
        ("/problems/not-found", HTTPStatus.NOT_FOUND),
    ],
)
def test_failures_are_counted_by_status(
    measured: Measured,
    path: str,
    status: HTTPStatus,
) -> None:
    """Failures, crashes included, are requests with the status answered."""
    measured.client.get(path)

    assert measured.counts() == {(GET, path, status): 1}
