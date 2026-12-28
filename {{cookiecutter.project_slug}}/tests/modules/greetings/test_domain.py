"""The greeting rules: pure functions, tested with plain values.

No fixture, fake or patch is needed, because the domain does no IO. Run
``make mutate`` to check that these tests notice every change to the rules.
"""

import pytest

from app.modules.greetings.domain import greet
from app.modules.greetings.models import Greeting


@pytest.mark.parametrize("name", ["Ada", "  Ada  ", "\tAda\n"])
def test_greet_returns_a_trimmed_greeting(name: str) -> None:
    """A valid name produces the specified greeting."""
    assert greet(name).unwrap() == Greeting(message="Hello, Ada!")


@pytest.mark.parametrize("name", ["", " ", "\t\n"])
def test_greet_rejects_blank_names(name: str) -> None:
    """A blank name is a failure value, rather than a raised exception."""
    error = greet(name).failure()

    assert isinstance(error, ValueError)
    assert str(error) == "Name must not be blank"


def test_greet_keeps_the_inner_spaces() -> None:
    """Only the ends of the name are trimmed."""
    assert greet(" Ada  Lovelace ").unwrap().message == "Hello, Ada  Lovelace!"
