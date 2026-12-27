"""How the greetings module reacts to events on the hub."""

from typing import TYPE_CHECKING

from loguru import logger

if TYPE_CHECKING:
    from app.modules.greetings.models import GreetingCreated


def handle_greeting_created(event: GreetingCreated) -> None:
    """Log that a greeting was created, without the name it addresses."""
    logger.info(
        "Greeting created, {length} characters", length=len(event.message)
    )
