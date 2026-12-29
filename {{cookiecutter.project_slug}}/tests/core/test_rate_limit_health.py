"""The health routes: never limited, whatever the client has asked."""

from http import HTTPStatus
from typing import Final

import pytest

from tests.core.limited import (
    LIMIT,
    LIVE,
    Clock,
    build_app,
    client_of,
    things,
    use_up,
)

REMAINING: Final = "ratelimit-remaining"
TOO_MANY: Final = HTTPStatus.TOO_MANY_REQUESTS
ROOT: Final = "/api"
ROOTED: Final = ROOT + LIVE


@pytest.mark.parametrize("path", [LIVE, "/health/ready"])
def test_the_health_routes_are_never_limited(path: str) -> None:
    """A platform's probes are not counted, and carry no limit headers."""
    client = client_of(build_app(Clock()))

    answers = [client.get(path) for _ in range(LIMIT + 1)]

    assert {answer.status_code for answer in answers} == {HTTPStatus.OK}
    assert "ratelimit-limit" not in answers[0].headers
    assert things(client).headers[REMAINING] == str(LIMIT - 1)


def test_only_the_health_routes_are_exempt() -> None:
    """A path that merely starts like them is limited."""
    client = client_of(build_app(Clock()))
    use_up(client, "/healthy")

    assert client.get("/healthy").status_code == TOO_MANY


def test_the_health_routes_are_exempt_with_a_root() -> None:
    """A proxy that strips a prefix does not make them limited."""
    client = client_of(build_app(Clock()), root_path=ROOT)

    answers = [client.get(ROOTED) for _ in range(LIMIT + 1)]

    assert {answer.status_code for answer in answers} == {HTTPStatus.OK}
