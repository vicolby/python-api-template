"""Properties of the greeting service that hold for any text."""

from typing import TYPE_CHECKING

from hypothesis import given
from hypothesis import strategies as st

from app.modules.greetings.service import GreetingService

if TYPE_CHECKING:
    from app.core.events import Event


@given(name=st.text())
def test_text_greets_trimmed_or_fails(name: str) -> None:
    """Any text greets, trimmed, or fails when it is blank."""
    published: list[Event] = []
    service = GreetingService(publish=published.append)

    outcome = service.greet(name)

    if name.strip():
        assert outcome.unwrap().message == f"Hello, {name.strip()}!"
        assert len(published) == 1
    else:
        assert isinstance(outcome.failure(), ValueError)
        assert not published
