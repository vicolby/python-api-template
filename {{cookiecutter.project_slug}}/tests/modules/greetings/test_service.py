"""The greeting service, tested with a recording ``publish``.

The rules are tested in ``test_domain.py``. Here, the service only has to
call them and announce what they decided.
"""

import dataclasses
from typing import TYPE_CHECKING

import pytest

from app.modules.greetings.models import GreetingCreated
from app.modules.greetings.service import GreetingService

if TYPE_CHECKING:
    from app.core.events import Event


def make_service() -> tuple[GreetingService, list[Event]]:
    """Build a service whose published events land in the list."""
    published: list[Event] = []
    return GreetingService(publish=published.append), published


def test_greet_returns_what_the_domain_decided() -> None:
    """The service answers with the greeting of the domain."""
    service, _ = make_service()

    assert service.greet("  Ada  ").unwrap().message == "Hello, Ada!"


def test_greet_returns_the_failure_of_the_domain() -> None:
    """A rejected name comes back as the domain's failure value."""
    service, _ = make_service()

    assert str(service.greet(" ").failure()) == "Name must not be blank"


def test_greet_publishes_the_created_greeting() -> None:
    """Each successful greeting is announced exactly once."""
    service, published = make_service()

    service.greet("Ada")

    assert published == [GreetingCreated(message="Hello, Ada!")]


def test_greet_publishes_nothing_for_a_blank_name() -> None:
    """A failure is not announced."""
    service, published = make_service()

    service.greet(" ")

    assert published == []


def test_repeated_greetings_are_independent() -> None:
    """A previous valid or invalid request cannot affect later results."""
    service, _ = make_service()
    service.greet("Grace")
    service.greet("")

    assert service.greet("Ada").unwrap().message == "Hello, Ada!"


def test_service_is_immutable() -> None:
    """The service holds only what it was built with."""
    service, _ = make_service()

    with pytest.raises(dataclasses.FrozenInstanceError):
        service.publish = print  # type: ignore[misc]
