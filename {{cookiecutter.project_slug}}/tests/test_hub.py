"""The message hub."""

import dataclasses

import pytest
from anyio.lowlevel import checkpoint

from app.core.events import Event
from app.hub import MessageHub
from app.modules.notifications import handlers as notifications_handlers
from app.modules.orders.models import OrderCreated, OrderStatusChanged


@dataclasses.dataclass(frozen=True, slots=True)
class Ping(Event):
    """An event with handlers in these tests."""


@dataclasses.dataclass(frozen=True, slots=True)
class Unheard(Event):
    """An event nothing reacts to."""


@dataclasses.dataclass
class Subscriber:
    """A handler that does some IO, then remembers the event, or fails."""

    received: list[Event] = dataclasses.field(default_factory=list)
    error: Exception | None = None
    previous: list[Event] = dataclasses.field(default_factory=list)
    seen_before: list[Event] = dataclasses.field(default_factory=list)

    async def __call__(self, event: Event) -> None:
        """Give the event loop a turn, as real IO does, and react."""
        self.seen_before.extend(self.previous)
        await checkpoint()
        if self.error is not None:
            raise self.error
        self.received.append(event)


def test_notifications_react_to_order_events() -> None:
    """The hub is the one place that joins orders to notifications."""
    assert dict(MessageHub.handlers) == {
        OrderCreated: (notifications_handlers.handle_order_created,),
        OrderStatusChanged: (
            notifications_handlers.handle_order_status_changed,
        ),
    }


@pytest.mark.anyio
async def test_publish_awaits_every_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The publisher continues once all handlers have finished their IO."""
    first = Subscriber()
    second = Subscriber(previous=first.received)
    ping = Ping()
    monkeypatch.setattr(MessageHub, "handlers", {Ping: (first, second)})

    await MessageHub.publish(ping)

    assert first.received == [ping]
    assert second.received == [ping]
    assert second.seen_before == [ping]


@pytest.mark.anyio
async def test_failure_is_logged_and_delivery_continues(
    monkeypatch: pytest.MonkeyPatch,
    log_messages: list[str],
) -> None:
    """A subscriber failure neither reaches the publisher nor skips others."""
    failing = Subscriber(error=RuntimeError("handler failed"))
    later = Subscriber()
    ping = Ping()
    monkeypatch.setattr(MessageHub, "handlers", {Ping: (failing, later)})

    await MessageHub.publish(ping)

    assert later.received == [ping]
    assert any(
        "Subscriber" in message
        and "Ping" in message
        and "handler failed" in message
        for message in log_messages
    )


@pytest.mark.anyio
async def test_other_event_types_are_not_handled(
    monkeypatch: pytest.MonkeyPatch,
    log_messages: list[str],
) -> None:
    """An event without handlers is logged and nothing runs."""
    heard = Subscriber()
    monkeypatch.setattr(MessageHub, "handlers", {Ping: (heard,)})

    await MessageHub.publish(Unheard())

    assert heard.received == []
    assert "No handlers for event: Unheard\n" in log_messages
