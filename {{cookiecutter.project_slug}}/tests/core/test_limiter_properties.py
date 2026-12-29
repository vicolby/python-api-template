"""Properties of the limiter that hold for any limit, clients and times."""

from typing import Final

from hypothesis import given
from hypothesis import strategies as st

from app.core.limiter import Policy, Window, WindowStore, count_request

MAX_LIMIT: Final = 20
MAX_WINDOW: Final = 120
MAX_DELAY: Final = 50.0
MAX_REQUESTS: Final = 100
MAX_TIME: Final = 1e6
KEYS: Final = tuple("abcdefghij")

policies = st.builds(
    Policy,
    limit=st.integers(min_value=1, max_value=MAX_LIMIT),
    window=st.integers(min_value=1, max_value=MAX_WINDOW),
    max_clients=st.integers(min_value=1, max_value=len(KEYS) - 2),
)
delays = st.floats(min_value=0, max_value=MAX_DELAY)
steps = st.lists(
    st.tuples(st.sampled_from(KEYS), delays), max_size=MAX_REQUESTS
)


def arrivals_of(
    gaps: list[tuple[str, float]],
) -> list[tuple[str, float]]:
    """Add up the gaps into the times of the requests: no turning back."""
    arrivals: list[tuple[str, float]] = []
    now: float = 0
    for key, delay in gaps:
        now += delay
        arrivals.append((key, now))
    return arrivals


@given(policy=policies, gaps=steps)
def test_the_store_stays_within_its_bound(
    policy: Policy,
    gaps: list[tuple[str, float]],
) -> None:
    """However many clients ask, the memory stays bounded."""
    store = WindowStore(policy)

    for key, now in arrivals_of(gaps):
        store.hit(key, now)

        assert len(store) <= policy.max_clients


@given(policy=policies, gaps=steps)
def test_no_client_is_allowed_over_the_limit(
    policy: Policy,
    gaps: list[tuple[str, float]],
) -> None:
    """Counted from its first request, a client gets ``limit`` at most.

    The store has room for every key here: evictions only ever forget a
    client, so with fewer places it may allow more than ``limit``.
    """
    store = WindowStore(
        Policy(policy.limit, policy.window, max_clients=len(KEYS)),
    )
    started: dict[str, float] = {}
    allowed: dict[str, int] = {}

    for key, now in arrivals_of(gaps):
        if now >= started.get(key, now) + policy.window:
            started.pop(key)
            allowed.pop(key)
        started.setdefault(key, now)
        if store.hit(key, now).allowed:
            allowed[key] = allowed.get(key, 0) + 1

        assert allowed.get(key, 0) <= policy.limit


@given(
    policy=policies,
    counted=st.integers(min_value=0, max_value=MAX_LIMIT),
    now=st.floats(min_value=0, max_value=MAX_TIME),
    left=st.floats(min_value=0.5, max_value=MAX_WINDOW),
)
def test_a_decision_agrees_with_its_window(
    policy: Policy,
    counted: int,
    now: float,
    left: float,
) -> None:
    """The remaining, the reset and the verdict agree with the count."""
    window = Window(
        ends=now + min(left, policy.window),
        count=min(counted, policy.limit),
    )

    after, decision = count_request(window, now, policy)

    assert 0 <= decision.remaining <= policy.limit
    assert 1 <= decision.reset <= policy.window
    assert decision.allowed == (window.count < policy.limit)
    assert after.count == min(window.count + 1, policy.limit)
    assert decision.remaining == policy.limit - after.count


@given(policy=policies, now=st.floats(min_value=0, max_value=MAX_TIME))
def test_a_full_window_that_ended_is_forgotten(
    policy: Policy,
    now: float,
) -> None:
    """After its end, a full window is as good as none."""
    _, decision = count_request(
        Window(ends=now, count=policy.limit),
        now,
        policy,
    )

    assert decision.allowed
    assert decision.remaining == policy.limit - 1
