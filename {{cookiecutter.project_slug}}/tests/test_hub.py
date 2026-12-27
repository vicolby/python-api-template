"""The message hub."""

import functools
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.core.events import Event
from app.hub import MessageHub
from app.modules.greetings.models import GreetingCreated

if TYPE_CHECKING:
    import pytest


@dataclass(frozen=True, slots=True)
class Ping(Event):
    """An event with handlers in these tests."""


@dataclass(frozen=True, slots=True)
class Unheard(Event):
    """An event nothing reacts to."""


def record(calls: list[tuple[str, Event]], name: str, event: Event) -> None:
    """Remember which handler received which event."""
    calls.append((name, event))


def test_greetings_module_handles_its_event(log_messages: list[str]) -> None:
    """Publishing a greeting runs the greetings handler, which logs it."""
    MessageHub.publish(GreetingCreated(message="Hello, Ada!"))

    assert log_messages == ["Greeting created, 11 characters\n"]


def test_handlers_run_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every handler of the event type gets the event, one after another."""
    calls: list[tuple[str, Event]] = []
    ping = Ping()
    monkeypatch.setattr(
        MessageHub,
        "handlers",
        {
            Ping: (
                functools.partial(record, calls, "first"),
                functools.partial(record, calls, "second"),
            ),
        },
    )

    MessageHub.publish(ping)

    assert calls == [("first", ping), ("second", ping)]


def test_other_event_types_are_not_handled(
    monkeypatch: pytest.MonkeyPatch,
    log_messages: list[str],
) -> None:
    """An event without handlers is logged and nothing runs."""
    calls: list[Event] = []
    monkeypatch.setattr(MessageHub, "handlers", {Ping: (calls.append,)})

    MessageHub.publish(Unheard())

    assert calls == []
    assert log_messages == ["No handlers for event: Unheard\n"]
