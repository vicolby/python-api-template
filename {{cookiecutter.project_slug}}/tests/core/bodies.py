"""Request bodies of a known size, for the tests of the body limit."""

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Iterator

LIMIT: Final = 100
CHUNK: Final = LIMIT // 4
NOTE: Final = b'{"title": "%b", "pages": 1}'
JSON: Final = (("Content-Type", "application/json"),)


def note(length: int) -> bytes:
    """Make a valid note of exactly this many bytes."""
    return NOTE % (b"x" * (length - len(NOTE % b"")))


def oversized(limit: int) -> bytes:
    """Make a body one byte over the limit."""
    return b"x" * (limit + 1)


def chunks(body: bytes) -> Iterator[bytes]:
    """Send a body as chunks, so that its length is not declared."""
    for start in range(0, len(body), CHUNK):
        yield body[start : start + CHUNK]
