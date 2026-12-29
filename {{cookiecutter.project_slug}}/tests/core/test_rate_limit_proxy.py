"""Rate limiting behind a proxy: whose address is the client's."""

from http import HTTPStatus
from typing import Final

from tests.core.limited import (
    LIMIT,
    OTHER_CLIENT,
    THINGS,
    Clock,
    build_app,
    client_of,
    use_up,
)

PROXY: Final = "X-Forwarded-For"
TOO_MANY: Final = HTTPStatus.TOO_MANY_REQUESTS
SAW: Final = "198.51.100.{}"
PROXYS_OWN: Final = "192.0.2.9"


def forwarded(address: str) -> dict[str, str]:
    """Say the address a proxy saw."""
    return {PROXY: address}


def lines(forged: str, appended: str) -> list[tuple[str, str]]:
    """Send the header twice: the caller's line, then the proxy's."""
    return [(PROXY, forged), (PROXY, appended)]


def test_clients_have_a_limit_each() -> None:
    """Another address is not refused for the first one's requests."""
    application = build_app(Clock())
    use_up(client_of(application))

    refused = client_of(application).get(THINGS)
    other = client_of(application, OTHER_CLIENT).get(THINGS)

    assert refused.status_code == TOO_MANY
    assert other.status_code == HTTPStatus.OK


def test_the_header_is_ignored_by_default() -> None:
    """A caller cannot pick its own client by sending a header."""
    client = client_of(build_app(Clock()))
    for index in range(LIMIT):
        client.get(THINGS, headers=forwarded(SAW.format(index)))

    refused = client.get(THINGS, headers=forwarded(SAW.format(LIMIT)))

    assert refused.status_code == TOO_MANY


def test_the_header_tells_the_clients_apart() -> None:
    """Behind a proxy, each address it forwards has its own limit."""
    client = client_of(build_app(Clock(), proxy_header=PROXY))
    for _ in range(LIMIT):
        client.get(THINGS, headers=forwarded(SAW.format(1)))

    refused = client.get(THINGS, headers=forwarded(SAW.format(1)))
    other = client.get(THINGS, headers=forwarded(SAW.format(2)))

    assert refused.status_code == TOO_MANY
    assert other.status_code == HTTPStatus.OK


def test_an_address_the_caller_forged_is_no_help() -> None:
    """The proxy appends the address it saw: the last one is the client."""
    client = client_of(build_app(Clock(), proxy_header=PROXY))
    for index in range(LIMIT):
        forged = f"{SAW.format(index)}, {PROXYS_OWN}"
        client.get(THINGS, headers=forwarded(forged))

    forged = f"{SAW.format(LIMIT)}, {PROXYS_OWN}"
    refused = client.get(THINGS, headers=forwarded(forged))

    assert refused.status_code == TOO_MANY


def test_a_line_the_caller_forged_is_no_help() -> None:
    """A proxy may add a line of its own: its last line is the client."""
    client = client_of(build_app(Clock(), proxy_header=PROXY))
    for index in range(LIMIT):
        client.get(THINGS, headers=lines(SAW.format(index), PROXYS_OWN))

    refused = client.get(THINGS, headers=lines(SAW.format(LIMIT), PROXYS_OWN))

    assert refused.status_code == TOO_MANY


def test_a_request_without_the_header_is_counted() -> None:
    """A request that did not come through the proxy has its connection."""
    client = client_of(build_app(Clock(), proxy_header=PROXY))
    for _ in range(LIMIT):
        client.get(THINGS)

    assert client.get(THINGS).status_code == TOO_MANY
