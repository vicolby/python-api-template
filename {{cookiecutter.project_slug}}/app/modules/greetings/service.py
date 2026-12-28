"""The greeting shell: fetch, decide with the domain, then act."""

import dataclasses
from typing import TYPE_CHECKING, final

from returns.pipeline import is_successful

from app.modules.greetings import domain
from app.modules.greetings.models import GreetingCreated

if TYPE_CHECKING:
    from returns.result import Result

    from app.core.events import Publish
    from app.modules.greetings.models import Greeting


@final
@dataclasses.dataclass(frozen=True, eq=False, slots=True)
class GreetingService:
    """Greets callers and announces each greeting it creates."""

    publish: Publish

    def greet(self, name: str) -> Result[Greeting, ValueError]:
        """Greet a nonblank name, without retaining the input."""
        outcome = domain.greet(name)
        if is_successful(outcome):
            self.publish(GreetingCreated(message=outcome.unwrap().message))
        return outcome
