"""The message hub: where events meet the handlers that react to them.

A service never calls another module. When something worth knowing happens,
it publishes an event, and the hub passes that event to every handler
registered for its type. A module reacts to events from any other
module with the functions in its own ``handlers.py``, and those functions are
listed in ``MessageHub.handlers``, the one place to read who reacts to what.
The hub is why modules need not import each other: only this file imports
the events of one module and the handlers of another.

Services receive ``MessageHub.publish`` as a ``publish`` argument, instead of
importing this module, because the hub imports the handlers of every module:
a service that imported it back would form an import cycle.

Handlers are coroutine functions, so a handler can do IO without blocking
the event loop. The hub awaits them one after another in registry order,
in the request that published the event. A handler's exception is logged
with the handler and event, and later handlers still run without failing
the publisher. This template has no task queue, so there is no delivery
outside the request.
"""

from collections.abc import Callable, Coroutine, Mapping, Sequence
from typing import TYPE_CHECKING, Any, ClassVar, final

from loguru import logger

from app.modules.notifications import handlers as notifications_handlers
from app.modules.orders.models import OrderCreated, OrderStatusChanged

if TYPE_CHECKING:
    from collections.abc import Iterator

    from app.core.events import Event

type EventHandler = Callable[[Any], Coroutine[Any, Any, None]]
"""A coroutine function reacting to one type of event, as listed in the hub."""

type Registry = Mapping[type[Event], Sequence[EventHandler]]
"""The handlers of each event type."""


async def _dispatch(
    event: Event, event_handlers: Iterator[EventHandler]
) -> None:
    """Await each handler, logging failures before continuing."""
    event_handler = next(event_handlers, None)
    if event_handler is None:
        return
    try:
        await event_handler(event)
    except Exception:
        logger.exception(
            "Handler {handler} failed for event {event}",
            handler=event_handler,
            event=type(event).__name__,
        )
    await _dispatch(event, event_handlers)


@final
class MessageHub:
    """Pass each published event to the handlers registered for its type."""

    handlers: ClassVar[Registry] = {
        OrderCreated: (notifications_handlers.handle_order_created,),
        OrderStatusChanged: (
            notifications_handlers.handle_order_status_changed,
        ),
    }

    @classmethod
    async def publish(cls, event: Event) -> None:
        """Run every handler registered for the event's type, and await them."""
        event_handlers = cls.handlers.get(type(event), ())
        if not event_handlers:
            logger.info(
                "No handlers for event: {name}",
                name=type(event).__name__,
            )
        await _dispatch(event, iter(event_handlers))
