"""How the greetings module reacts to its events."""

from app.modules.greetings.handlers import handle_greeting_created
from app.modules.greetings.models import GreetingCreated


def test_greeting_is_logged_without_name(
    log_messages: list[str],
) -> None:
    """The log says a greeting was created, and nothing about its caller."""
    handle_greeting_created(GreetingCreated(message="Hello, Ada!"))

    assert log_messages == ["Greeting created, 11 characters\n"]
