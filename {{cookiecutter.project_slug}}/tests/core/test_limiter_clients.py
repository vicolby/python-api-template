"""How a request is told to be a client: addresses and proxy headers."""

from typing import Final

import pytest

from app.core.limiter import UNKNOWN_CLIENT, parse_address, pick_client

ALICE: Final = "203.0.113.1"
BOB: Final = "203.0.113.2"
CAROL: Final = "203.0.113.3"
V4: Final = "203.0.113.9"
NETWORK: Final = "2001:db8:1:2::/64"


@pytest.mark.parametrize(
    ("text", "client"),
    [
        (V4, V4),
        (f" {V4} ", V4),
        (f"::ffff:{V4}", V4),
        ("2001:db8:1:2:3:4:5:6", NETWORK),
        ("2001:db8:1:2:ffff::1", NETWORK),
        ("2001:db8:1:3::1", "2001:db8:1:3::/64"),
        ("::1", "::/64"),
    ],
)
def test_an_address_names_its_client(text: str, client: str) -> None:
    """IPv4 clients are told by address, IPv6 ones by their /64 network."""
    assert parse_address(text) == client


@pytest.mark.parametrize("text", ["", "unknown", "203.0.113", "1.2.3.4:80"])
def test_text_that_is_no_address_has_no_client(text: str) -> None:
    """The header of a proxy is not trusted to hold an address."""
    assert parse_address(text) is None


def test_the_peer_is_the_client_without_a_proxy() -> None:
    """The header is ignored unless the caller passes it."""
    assert pick_client(ALICE, None) == ALICE
    assert pick_client(None, None) == UNKNOWN_CLIENT


def test_the_last_proxy_address_is_the_client() -> None:
    """The ones before it are what the caller claimed."""
    assert pick_client(CAROL, f"198.51.100.7, {ALICE}") == ALICE
    assert pick_client(CAROL, BOB) == BOB


@pytest.mark.parametrize("header", ["", "garbage", f"{ALICE}, garbage", ","])
def test_a_bad_proxy_header_falls_back_to_peer(header: str) -> None:
    """A caller cannot pick its own key by writing nonsense."""
    assert pick_client(CAROL, header) == CAROL


def test_a_peer_that_is_no_address_keeps_its_name() -> None:
    """A test client or a socket path is still one client."""
    assert pick_client("testclient", None) == "testclient"
