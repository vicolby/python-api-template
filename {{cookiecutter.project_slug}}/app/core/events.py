"""What a service needs to announce that something happened."""

import dataclasses
from collections.abc import Awaitable, Callable


@dataclasses.dataclass(frozen=True, slots=True)
class Event:
    """Base of every application event: an immutable fact that happened.

    A module defines its events in ``models.py`` by subclassing this, and
    ``app.hub`` decides which handlers react to each of them.
    """


type Publish = Callable[[Event], Awaitable[None]]
"""How a service announces an event, given to it as ``MessageHub.publish``."""
