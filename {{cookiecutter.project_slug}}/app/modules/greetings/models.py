"""The greeting value and the event announcing it."""

import dataclasses
from typing import final

from app.core.events import Event


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Greeting:
    """A message addressed to the caller."""

    message: str


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class GreetingCreated(Event):
    """A greeting was created for a caller."""

    message: str
