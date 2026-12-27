"""The event base."""

import dataclasses

import pytest

from app.core.events import Event


def test_events_are_immutable() -> None:
    """An event is a fact that happened, so nothing can change it."""
    with pytest.raises(dataclasses.FrozenInstanceError):
        Event().anything = 1  # type: ignore[attr-defined]
