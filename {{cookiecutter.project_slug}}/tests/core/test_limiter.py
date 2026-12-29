"""The fixed window: counts, ends, evictions and the clients' names."""

from typing import Final

from app.core.limiter import (
    Decision,
    Policy,
    Window,
    WindowStore,
    count_request,
)

LIMIT: Final = 3
WINDOW: Final = 60
START: Final = 1000.0
POLICY: Final = Policy(limit=LIMIT, window=WINDOW, max_clients=2)
ALICE: Final = "203.0.113.1"
BOB: Final = "203.0.113.2"
CAROL: Final = "203.0.113.3"
LATER: Final = START + WINDOW
MIDDLE: Final = START + WINDOW / 2


def hit(store: WindowStore) -> Decision:
    """Count a request of the first client, as the window starts."""
    return store.hit(ALICE, START)


def test_the_first_request_starts_a_window() -> None:
    """The window ends one window after the request, with one counted."""
    window, decision = count_request(None, START, POLICY)

    assert window == Window(ends=LATER, count=1)
    assert decision.allowed
    assert decision.limit == LIMIT
    assert decision.remaining == LIMIT - 1
    assert decision.reset == WINDOW


def test_requests_count_down_to_the_limit() -> None:
    """The last request allowed has nothing left, the next is refused."""
    store = WindowStore(POLICY)

    decisions = [hit(store) for _ in range(LIMIT + 1)]

    allowed = [decision.allowed for decision in decisions]
    remaining = [decision.remaining for decision in decisions]
    assert allowed == [True, True, True, False]
    assert remaining == [2, 1, 0, 0]


def test_reset_rounds_up_to_whole_seconds() -> None:
    """A client told to wait that long is never early."""
    store = WindowStore(POLICY)
    hit(store)

    assert store.hit(ALICE, START + 0.5).reset == WINDOW
    assert store.hit(ALICE, MIDDLE).reset == WINDOW // 2
    assert store.hit(ALICE, LATER - 0.5).reset == 1


def test_a_refused_request_is_not_counted() -> None:
    """Asking again over the limit does not push the end of the window."""
    window = Window(ends=LATER, count=LIMIT)

    after, decision = count_request(window, START, POLICY)

    assert not decision.allowed
    assert after == window
    assert decision.reset == WINDOW


def test_a_window_that_ended_starts_again() -> None:
    """At the end of the window, and not a moment before, the count restarts."""
    store = WindowStore(POLICY)
    for _ in range(LIMIT):
        hit(store)

    assert not store.hit(ALICE, LATER - 0.5).allowed
    assert store.hit(ALICE, LATER).remaining == LIMIT - 1


def test_clients_are_counted_apart() -> None:
    """One client over its limit does not refuse another."""
    store = WindowStore(POLICY)
    for _ in range(LIMIT + 1):
        hit(store)

    assert not hit(store).allowed
    assert store.hit(BOB, START).allowed


def test_windows_that_ended_are_dropped() -> None:
    """The store holds only the clients whose windows are still going."""
    store = WindowStore(POLICY)
    hit(store)
    store.hit(BOB, MIDDLE)

    store.hit(CAROL, LATER + 1)

    assert set(store.windows) == {BOB, CAROL}


def test_the_oldest_window_goes_when_full() -> None:
    """A new client is counted, and the memory stays at its bound."""
    store = WindowStore(POLICY)
    store.hit(ALICE, START)
    store.hit(BOB, START + 1)

    assert store.hit(CAROL, START + 2).remaining == LIMIT - 1

    assert len(store) == POLICY.max_clients
    assert set(store.windows) == {BOB, CAROL}


def test_a_known_client_never_evicts_another() -> None:
    """Only a new client takes the place of another."""
    store = WindowStore(POLICY)
    store.hit(ALICE, START)
    store.hit(BOB, START + 1)

    assert store.hit(ALICE, START + 2).remaining == LIMIT - 2

    assert set(store.windows) == {ALICE, BOB}
