"""The greeting value."""

import dataclasses
from typing import final


@final
@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Greeting:
    """A message addressed to the caller."""

    message: str
