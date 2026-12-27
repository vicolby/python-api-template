"""The greeting rules, as pure functions.

Nothing here touches the outside world: no database, HTTP client, logger,
clock, randomness or environment. A function answers from its arguments
alone, so a test needs no fixtures and mutation testing can check it with
``make mutate``. ``service.py`` fetches what these functions need, calls
them, and does something with the answer.
"""

from returns.result import Failure, Result, Success

from app.modules.greetings.models import Greeting


def greet(name: str) -> Result[Greeting, ValueError]:
    """Greet a nonblank name, trimmed, or fail with the reason."""
    normalized = name.strip()
    if not normalized:
        return Failure(ValueError("Name must not be blank"))
    return Success(Greeting(message=f"Hello, {normalized}!"))
