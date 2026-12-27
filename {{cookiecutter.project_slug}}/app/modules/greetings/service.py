"""Greeting validation, returning failures as values."""

import dataclasses
from typing import TYPE_CHECKING, final

from returns.result import Failure, Result, Success

from app.modules.greetings.models import Greeting, GreetingCreated

if TYPE_CHECKING:
    from app.core.events import Publish


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class GreetingService:
    """Greets callers and announces each greeting it creates.

    The service keeps no request data. It announces events through
    ``publish``, which the route gives it as ``MessageHub.publish``.
    """

    publish: Publish

    def greet(self, name: str) -> Result[Greeting, ValueError]:
        """Greet a nonblank name, without retaining the input."""
        normalized = name.strip()
        if not normalized:
            return Failure(ValueError("Name must not be blank"))
        greeting = Greeting(message=f"Hello, {normalized}!")
        self.publish(GreetingCreated(message=greeting.message))
        return Success(greeting)
