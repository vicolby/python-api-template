"""The event base."""

import dataclasses
from typing import final

import pytest

from app.core.events import Event


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class _Happened(Event):
    """An event a module could define."""

    what: str


def test_events_are_immutable() -> None:
    """An event is a fact that happened, so nothing can change it."""
    event = _Happened(what="created")

    with pytest.raises(dataclasses.FrozenInstanceError):
        event.what = "deleted"  # type: ignore[misc]
