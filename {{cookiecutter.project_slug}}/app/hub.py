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
the event loop. The hub starts them together and awaits them all, in the
request that published the event: a handler must not depend on another one
having run. A handler that fails cancels the others, and the failure reaches
the publisher inside an ``ExceptionGroup``. This template has no task queue,
so there is no delivery outside the request.
"""

import asyncio
from collections.abc import Callable, Coroutine, Mapping, Sequence
from typing import TYPE_CHECKING, Any, ClassVar, final

from loguru import logger

from app.modules.notifications import handlers as notifications_handlers
from app.modules.orders.models import OrderCreated, OrderStatusChanged

if TYPE_CHECKING:
    from app.core.events import Event

type EventHandler = Callable[[Any], Coroutine[Any, Any, None]]
"""A coroutine function reacting to one type of event, as listed in the hub."""

type Registry = Mapping[type[Event], Sequence[EventHandler]]
"""The handlers of each event type."""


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
        async with asyncio.TaskGroup() as deliveries:
            for event_handler in event_handlers:
                deliveries.create_task(event_handler(event))
