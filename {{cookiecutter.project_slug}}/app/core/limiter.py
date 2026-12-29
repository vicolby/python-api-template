"""Fixed-window rate limiting, as pure logic.

Nothing here reads a clock, the network or the settings: the caller says what
time it is, which client is asking and what the limit is, so every result is
decided by the arguments and the counts held so far. ``app/core/rate_limit.py``
does the IO around it.

A client gets ``limit`` requests in each window of ``window`` seconds. The
window starts at the client's first request and ends ``window`` seconds
later, when the count starts again. A fixed window is cheap, one count and
one end time per client, but a client can use its limit twice around the end
of a window: at most twice ``limit`` requests in any ``window`` seconds.
"""

import dataclasses
import ipaddress
import math
from collections import OrderedDict
from typing import Final

UNKNOWN_CLIENT: Final = "unknown"
# The size of the network an IPv6 client is told by: a household or a host
# is given a whole one, so its other addresses are not a way around the limit.
IPV6_PREFIX: Final = 64


@dataclasses.dataclass(frozen=True, slots=True)
class Policy:
    """How many requests a client may make, and how much memory that takes."""

    limit: int
    window: int
    max_clients: int


@dataclasses.dataclass(frozen=True, slots=True)
class Window:
    """What is known of a client in its current window."""

    ends: float
    count: int


@dataclasses.dataclass(frozen=True, slots=True)
class Decision:
    """The answer to one request, and what to tell the client of its limit."""

    allowed: bool
    limit: int
    remaining: int
    # Whole seconds until the count starts again: at least 1, at most the
    # window, so that a client told to wait that long is not early.
    reset: int


def count_request(
    window: Window | None,
    now: float,
    policy: Policy,
) -> tuple[Window, Decision]:
    """Count a request at ``now`` in the client's window, if it has one.

    A window that has ended, or none, is replaced by a new one that starts
    now. A request over the limit is refused and not counted, so a client
    that keeps asking is not made to wait longer.
    """
    if window is None or window.ends <= now:
        window = Window(ends=now + policy.window, count=0)
    # Adding and taking away a float may leave a hair over the window.
    reset = min(policy.window, math.ceil(window.ends - now))
    if window.count >= policy.limit:
        return window, Decision(
            allowed=False,
            limit=policy.limit,
            remaining=0,
            reset=reset,
        )
    counted = dataclasses.replace(window, count=window.count + 1)
    remaining = policy.limit - counted.count
    return counted, Decision(
        allowed=True,
        limit=policy.limit,
        remaining=remaining,
        reset=reset,
    )


class WindowStore:
    """The windows of at most ``policy.max_clients`` clients, by key.

    The windows are kept in the order they started, and they all last as
    long, so the one that ends first is always the oldest. Windows that have
    ended are dropped first. When the store is still full for a client that
    is new, the oldest window is dropped for it: its client is the closest
    to a new window anyway. So the memory is bounded however many clients ask,
    and clients that flood the store with keys can only free the counts of
    others for what is left of their windows.

    A store is not safe to share across threads. ``now`` must never go back.
    """

    def __init__(self, policy: Policy) -> None:
        """Start with no client counted."""
        self.policy = policy
        self.windows: OrderedDict[str, Window] = OrderedDict()

    def __len__(self) -> int:
        """Count the clients held, ended windows not yet dropped included."""
        return len(self.windows)

    def hit(self, key: str, now: float) -> Decision:
        """Count a request of the client ``key`` at ``now``, and decide it."""
        self.drop_ended(now)
        window = self.windows.get(key)
        if window is None and len(self.windows) >= self.policy.max_clients:
            self.windows.popitem(last=False)
        counted, decision = count_request(window, now, self.policy)
        self.windows[key] = counted
        return decision

    def drop_ended(self, now: float) -> None:
        """Forget the windows that ended at or before ``now``."""
        while self.windows:
            oldest = next(iter(self.windows.values()))
            if oldest.ends > now:
                return
            self.windows.popitem(last=False)


def parse_address(text: str) -> str | None:
    """Name the client behind an IP address, or ``None`` if it is not one.

    An IPv4 address names a client, and so does an IPv4 address mapped into
    IPv6. An IPv6 address names its network of ``IPV6_PREFIX`` bits.
    """
    try:
        address = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        network = ipaddress.IPv6Network((address, IPV6_PREFIX), strict=False)
        return str(network)
    return str(address)


def pick_client(peer: str | None, proxied: str | None) -> str:
    """Name the client of a request, by its key in the store.

    ``proxied`` is the value of the header a trusted proxy sets to the
    address it saw, if the settings name one. A proxy adds the address to the
    end of the list, so the last one is the one to trust: the others are
    whatever the caller sent. A missing or malformed value, or none, falls
    back to the ``peer`` that is connected, and then to ``UNKNOWN_CLIENT``.
    """
    if proxied:
        client = parse_address(proxied.rsplit(",", 1)[-1])
        if client is not None:
            return client
    if peer is not None:
        return parse_address(peer) or peer
    return UNKNOWN_CLIENT
