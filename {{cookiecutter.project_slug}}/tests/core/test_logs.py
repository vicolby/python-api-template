"""Logging through loguru."""

import logging
from typing import TYPE_CHECKING

import pytest
from loguru import logger

from app.core.config import Settings
from app.core.logs import configure_logging

if TYPE_CHECKING:
    from collections.abc import Iterator

MESSAGE = "something happened"
CALLER_NAME = "Ada Lovelace"


@pytest.fixture(autouse=True)
def _restore_logging() -> Iterator[None]:
    """Leave loguru and the standard library as the test found them."""
    root = logging.getLogger()
    handlers = root.handlers.copy()
    level = root.level
    yield
    logger.remove()
    root.handlers = handlers
    root.setLevel(level)


def fail_for(name: str) -> None:
    """Fail on a line that uses the name, as request code might."""
    raise ValueError(len(name))


def test_tracebacks_leave_out_variable_values(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A logged traceback does not show what its variables held."""
    configure_logging(Settings())
    try:
        fail_for(CALLER_NAME)
    except ValueError:
        logging.getLogger("some.library").exception(MESSAGE)

    logged = capsys.readouterr().err
    assert "fail_for" in logged
    assert CALLER_NAME not in logged


def test_standard_library_records_reach_loguru() -> None:
    """Records from libraries such as uvicorn are logged through loguru."""
    configure_logging(Settings())
    messages: list[str] = []
    logger.add(messages.append, format="{name}: {message}")

    logging.getLogger("some.library").warning(MESSAGE)

    assert messages == [f"some.library: {MESSAGE}\n"]


def test_unnamed_level_records_reach_loguru() -> None:
    """Records at levels loguru has no name for are logged, not raised."""
    unnamed_level = 15
    configure_logging(Settings())
    messages: list[str] = []
    logger.add(messages.append, format="{level.no}: {message}")

    logging.getLogger("some.library").log(unnamed_level, MESSAGE)

    assert messages == [f"{unnamed_level}: {MESSAGE}\n"]


def test_uvicorn_records_reach_loguru() -> None:
    """Uvicorn's own handlers are replaced, so its logs are not bypassed."""
    uvicorn_logger = logging.getLogger("uvicorn.error")
    uvicorn_logger.addHandler(logging.NullHandler())
    configure_logging(Settings())
    messages: list[str] = []
    logger.add(messages.append, format="{message}")

    uvicorn_logger.error(MESSAGE)

    assert messages == [f"{MESSAGE}\n"]


def test_level_filters_records(capsys: pytest.CaptureFixture[str]) -> None:
    """Records below the configured level are dropped."""
    configure_logging(Settings(log_level="ERROR"))

    logger.warning(MESSAGE)
    logger.error(MESSAGE)

    assert capsys.readouterr().err.count(MESSAGE) == 1
