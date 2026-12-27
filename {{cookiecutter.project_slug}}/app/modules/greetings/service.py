"""Pure greeting validation, returning failures as values."""

from returns.result import Failure, Result, Success

from app.modules.greetings.models import Greeting


def greet(name: str) -> Result[Greeting, ValueError]:
    """Greet a nonblank name, without retaining the input."""
    normalized = name.strip()
    if not normalized:
        return Failure(ValueError("Name must not be blank"))
    return Success(Greeting(message=f"Hello, {normalized}!"))
