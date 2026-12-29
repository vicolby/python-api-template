"""Rate limiting in the real app: off by default, then set by variables."""

from http import HTTPStatus
from typing import TYPE_CHECKING, Final

import pytest

from tests.core.browser import ALLOW_ORIGIN, APP, HEALTH, ORIGIN, ORIGINS
from tests.core.probes import serve
from tests.problems import PROBLEM

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi.testclient import TestClient

THINGS: Final = "/things/1"
ENABLED: Final = "RATE_LIMIT_ENABLED"
REQUESTS: Final = "RATE_LIMIT_REQUESTS"
PROXY: Final = "X-Forwarded-For"
FEW: Final = 3
MANY: Final = 150
TOO_MANY: Final = HTTPStatus.TOO_MANY_REQUESTS
ON: Final = "true"


@pytest.fixture
def limited(configure: Callable[[str, str], None]) -> TestClient:
    """Serve the app with a limit of one request."""
    configure(ENABLED, ON)
    configure(REQUESTS, "1")
    return serve()


def test_rate_limiting_is_off_by_default() -> None:
    """No request is refused, and no answer has the headers."""
    served = serve()

    answers = [served.get(THINGS) for _ in range(MANY)]

    assert {answer.status_code for answer in answers} == {HTTPStatus.OK}
    assert "ratelimit-limit" not in answers[0].headers


def test_the_variables_set_the_limit(
    configure: Callable[[str, str], None],
) -> None:
    """The requests and the window are the ones of the settings."""
    configure(ENABLED, ON)
    configure(REQUESTS, str(FEW))
    configure("RATE_LIMIT_WINDOW", "30")
    served = serve()

    answers = [served.get(THINGS) for _ in range(FEW + 1)]

    statuses = [answer.status_code for answer in answers]
    assert statuses.count(HTTPStatus.OK) == FEW
    assert statuses[-1] == TOO_MANY
    assert answers[0].headers["ratelimit-limit"] == str(FEW)
    assert answers[0].headers["ratelimit-reset"] == "30"
    assert answers[-1].headers["retry-after"] in {"29", "30"}


def test_a_refusal_has_an_id_and_the_hardening(
    limited: TestClient,
) -> None:
    """The 429 goes through the request context and the hardening."""
    limited.get(THINGS)

    refused = limited.get(THINGS, headers={"X-Request-ID": "abc-123"})

    assert refused.status_code == TOO_MANY
    assert refused.headers["content-type"] == PROBLEM
    assert refused.headers["x-request-id"] == "abc-123"
    assert refused.headers["x-content-type-options"] == "nosniff"
    assert "strict-transport-security" in refused.headers


def test_a_browser_may_read_the_refusal(
    configure: Callable[[str, str], None],
) -> None:
    """The 429 carries the CORS permission of a listed origin."""
    configure(ORIGINS, APP)
    configure(ENABLED, ON)
    configure(REQUESTS, "1")
    served = serve()
    served.get(THINGS)

    refused = served.get(THINGS, headers={ORIGIN: APP})

    assert refused.status_code == TOO_MANY
    assert refused.headers[ALLOW_ORIGIN] == APP


def test_the_health_routes_stay_available(limited: TestClient) -> None:
    """A client over its limit still gets its probes answered."""
    limited.get(THINGS)
    assert limited.get(THINGS).status_code == TOO_MANY

    assert limited.get(HEALTH).status_code == HTTPStatus.OK


def test_the_proxy_header_comes_from_the_settings(
    configure: Callable[[str, str], None],
) -> None:
    """With the header named, clients forwarded by the proxy are apart."""
    configure(ENABLED, ON)
    configure(REQUESTS, "1")
    configure("RATE_LIMIT_PROXY_HEADER", PROXY)
    served = serve()
    first = {PROXY: "198.51.100.1"}
    second = {PROXY: "198.51.100.2"}

    answers = [
        served.get(THINGS, headers=headers)
        for headers in (first, second, first)
    ]

    assert [answer.status_code for answer in answers] == [
        HTTPStatus.OK,
        HTTPStatus.OK,
        TOO_MANY,
    ]
