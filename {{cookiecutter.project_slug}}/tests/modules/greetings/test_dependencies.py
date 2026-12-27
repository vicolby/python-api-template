"""The dependencies of the greetings routes."""

from app.hub import MessageHub
from app.modules.greetings.dependencies import get_service


def test_service_announces_on_the_hub() -> None:
    """The route's service publishes through the message hub."""
    assert get_service().publish == MessageHub.publish
