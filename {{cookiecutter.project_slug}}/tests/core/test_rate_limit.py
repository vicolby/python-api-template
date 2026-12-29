"""Rate limiting: headers, the 429 problem and the exempt routes."""

from http import HTTPStatus
from typing import Final

from tests.core.limited import (
    LIMIT,
    THINGS,
    WINDOW,
    Clock,
    build_app,
    client_of,
    things,
    use_up,
)
from tests.problems import PROBLEM, problem, read_problem

SPENT: Final = 10
REMAINING: Final = "ratelimit-remaining"
TOO_MANY: Final = HTTPStatus.TOO_MANY_REQUESTS


def test_an_answer_says_what_is_left_of_the_limit() -> None:
    """The headers count down with each request."""
    client = client_of(build_app(Clock()))

    first = client.get(THINGS)
    last = client.get(THINGS)

    assert first.status_code == HTTPStatus.OK
    assert first.headers["ratelimit-limit"] == str(LIMIT)
    assert first.headers[REMAINING] == str(LIMIT - 1)
    assert first.headers["ratelimit-reset"] == str(WINDOW)
    assert last.headers[REMAINING] == "0"


def test_an_answer_has_no_retry_after() -> None:
    """Only a refusal tells the caller to wait."""
    client = client_of(build_app(Clock()))

    assert "retry-after" not in things(client).headers


def test_a_request_over_the_limit_is_refused() -> None:
    """The caller is told how long to wait, as a problem."""
    client = client_of(build_app(Clock()))
    use_up(client)

    refused = client.get(THINGS)

    assert refused.status_code == TOO_MANY
    assert read_problem(refused) == problem(
        TOO_MANY,
        "Too many requests: try again later.",
    )
    assert refused.headers["content-type"] == PROBLEM


def test_a_refusal_says_when_to_come_back() -> None:
    """``Retry-After`` and the reset are the seconds left in the window."""
    clock = Clock()
    client = client_of(build_app(clock))
    use_up(client)
    clock.now += SPENT

    refused = client.get(THINGS)

    wait = str(WINDOW - SPENT)
    assert refused.headers["retry-after"] == wait
    assert refused.headers["ratelimit-reset"] == wait
    assert refused.headers[REMAINING] == "0"


def test_a_client_is_served_when_the_wait_is_over() -> None:
    """Waiting for ``Retry-After`` seconds is enough."""
    clock = Clock()
    client = client_of(build_app(clock))
    use_up(client)
    clock.now += int(things(client).headers["retry-after"])

    again = client.get(THINGS)

    assert again.status_code == HTTPStatus.OK
    assert again.headers[REMAINING] == str(LIMIT - 1)
