"""Where the logs go: off the calling thread, and not twice."""

import logging
import sys
import threading
from typing import TYPE_CHECKING

from fastapi.testclient import TestClient
from loguru import logger

from app.core.config import Settings
from app.core.logs import configure_logging, drain_logging
from app.main import create_app
from tests.logs import flush_logs

if TYPE_CHECKING:
    import pytest

MESSAGE = "something happened"


class RecordingStream:
    """A stderr that remembers which threads wrote to it."""

    def __init__(self) -> None:
        """Start with no writer."""
        self.writers: list[int] = []

    def write(self, _: str) -> None:
        """Remember the thread that writes."""
        self.writers.append(threading.get_ident())

    def flush(self) -> None:
        """Accept the flush of the sink."""


def test_logs_are_written_off_the_calling_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A record is queued, so a slow stream never blocks the caller."""
    stream = RecordingStream()
    monkeypatch.setattr(sys, "stderr", stream)
    configure_logging(Settings())

    logger.info(MESSAGE)
    flush_logs()

    assert stream.writers
    assert threading.get_ident() not in stream.writers


def test_uvicorn_access_records_are_dropped() -> None:
    """The access log of the app replaces uvicorn's, so none is doubled."""
    access_logger = logging.getLogger("uvicorn.access")
    access_logger.addHandler(logging.NullHandler())
    access_logger.propagate = True
    configure_logging(Settings())
    messages: list[str] = []
    logger.add(messages.append, format="{message}")

    access_logger.info("GET /health/live 200")

    assert not messages


def test_draining_writes_the_queue_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Queued records are written, and later ones by the caller."""
    stream = RecordingStream()
    monkeypatch.setattr(sys, "stderr", stream)
    configure_logging(Settings())
    logger.info(MESSAGE)

    drain_logging(Settings())
    logger.info(MESSAGE)

    assert len(stream.writers) == len([MESSAGE, MESSAGE])
    assert stream.writers[0] != threading.get_ident()
    assert stream.writers[-1] == threading.get_ident()


def test_a_stopped_app_logs_directly(monkeypatch: pytest.MonkeyPatch) -> None:
    """The app drains the logs as it stops, so the last ones are not lost."""
    stream = RecordingStream()
    monkeypatch.setattr(sys, "stderr", stream)

    with TestClient(create_app()):
        logger.info(MESSAGE)
    logger.info(MESSAGE)

    assert stream.writers[-1] == threading.get_ident()
