"""The message hub: where events meet the handlers that react to them.

A service never calls another module. When something worth knowing happens,
it publishes an event, and the hub passes that event to every handler
registered for its type, in order. A module reacts to events from any other
module with the functions in its own ``handlers.py``, and those functions are
listed in ``MessageHub.handlers``, the one place to read who reacts to what.

Services receive ``MessageHub.publish`` as a ``publish`` argument, instead of
importing this module, because the hub imports the handlers of every module:
a service that imported it back would form an import cycle. Handlers run
synchronously, one after another, in the request that published the event.
An exception in a handler reaches the publisher. This template has no task
queue, so there is no asynchronous delivery.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any, ClassVar, final

from loguru import logger

from app.modules.greetings import handlers as greetings_handlers
from app.modules.greetings.models import GreetingCreated

if TYPE_CHECKING:
    from app.core.events import Event

type EventHandler = Callable[[Any], None]
"""A function reacting to one type of event, as listed in the hub."""

type Registry = Mapping[type[Event], Sequence[EventHandler]]
"""The handlers of each event type, in the order they run."""


@final
class MessageHub:
    """Pass each published event to the handlers registered for its type."""

    handlers: ClassVar[Registry] = {
        GreetingCreated: (greetings_handlers.handle_greeting_created,),
    }

    @classmethod
    def publish(cls, event: Event) -> None:
        """Run every handler registered for the type of the event, in order."""
        event_handlers = cls.handlers.get(type(event), ())
        if not event_handlers:
            logger.info(
                "No handlers for event: {name}",
                name=type(event).__name__,
            )
        for event_handler in event_handlers:
            event_handler(event)
