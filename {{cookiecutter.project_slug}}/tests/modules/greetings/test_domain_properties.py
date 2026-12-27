"""Properties of the greeting rules that hold for any text."""

from hypothesis import given
from hypothesis import strategies as st

from app.modules.greetings.domain import greet


@given(name=st.text())
def test_text_greets_trimmed_or_fails(name: str) -> None:
    """Any text greets, trimmed, or fails when it is blank."""
    outcome = greet(name)

    if name.strip():
        assert outcome.unwrap().message == f"Hello, {name.strip()}!"
    else:
        assert isinstance(outcome.failure(), ValueError)
