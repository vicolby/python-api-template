"""Pure greeting rules, with IO owned by the service."""

from returns.result import Failure, Result, Success

from app.modules.greetings.models import Greeting


def greet(name: str) -> Result[Greeting, ValueError]:
    """Greet a nonblank name, trimmed, or fail with the reason."""
    normalized = name.strip()
    if not normalized:
        return Failure(ValueError("Name must not be blank"))
    return Success(Greeting(message=f"Hello, {normalized}!"))
