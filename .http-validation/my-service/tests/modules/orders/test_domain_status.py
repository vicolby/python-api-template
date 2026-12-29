"""The status state machine: a pure function, checked on every pair."""

import pytest

from app.modules.orders.domain import next_status
from app.modules.orders.exceptions import InvalidTransitionError
from app.modules.orders.models import Status

ALLOWED = frozenset(
    (
        (Status.NEW, Status.PAID),
        (Status.NEW, Status.CANCELLED),
        (Status.PAID, Status.SHIPPED),
        (Status.PAID, Status.CANCELLED),
    ),
)


@pytest.mark.parametrize("current", list(Status))
@pytest.mark.parametrize("target", list(Status))
def test_only_the_edges_of_the_machine_pass(
    current: Status,
    target: Status,
) -> None:
    """New goes to paid or cancelled, paid to shipped or cancelled."""
    outcome = next_status(current, target)

    if (current, target) in ALLOWED:
        assert outcome.unwrap() == target
    else:
        assert isinstance(outcome.failure(), InvalidTransitionError)


def test_a_refusal_names_both_statuses() -> None:
    """The failure says where the order was, and where it was sent."""
    error = next_status(Status.SHIPPED, Status.NEW).failure()

    assert str(error) == "An order cannot go from shipped to new"
