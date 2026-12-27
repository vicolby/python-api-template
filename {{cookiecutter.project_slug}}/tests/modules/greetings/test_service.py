"""The greeting service, tested through its pure interface."""

import pytest

from app.modules.greetings.service import greet


@pytest.mark.parametrize("name", ["Ada", "  Ada  "])
def test_greet_returns_a_trimmed_greeting(name: str) -> None:
    """A valid name produces the specified greeting."""
    assert greet(name).unwrap().message == "Hello, Ada!"


@pytest.mark.parametrize("name", ["", " ", "\t\n"])
def test_greet_rejects_blank_names(name: str) -> None:
    """A blank name is a failure value, rather than a raised exception."""
    error = greet(name).failure()

    assert isinstance(error, ValueError)
    assert str(error) == "Name must not be blank"


def test_repeated_greetings_are_independent() -> None:
    """A previous valid or invalid request cannot affect later results."""
    greet("Grace")
    greet("")

    assert greet("Ada").unwrap().message == "Hello, Ada!"
