"""Logging through loguru, with the standard library routed into it."""

import functools
import logging
import sys
from typing import TYPE_CHECKING, override

from loguru import logger

if TYPE_CHECKING:
    from loguru import Record

    from app.core.config import Settings

# Loggers that uvicorn gives their own handlers, which would bypass loguru.
FRAMEWORK_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")


def copy_origin(record: logging.LogRecord, entry: Record) -> None:
    """Make a loguru entry say it was logged where the record was."""
    entry["name"] = record.name
    entry["function"] = record.funcName
    entry["line"] = record.lineno


class InterceptHandler(logging.Handler):
    """Hand standard library log records, such as uvicorn's, to loguru."""

    @override
    def emit(self, record: logging.LogRecord) -> None:
        """Log the record through loguru, as its own logger and line."""
        level: str | int
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        logger.patch(functools.partial(copy_origin, record)).opt(
            exception=record.exc_info,
        ).log(level, record.getMessage())


def configure_logging(settings: Settings) -> None:
    """Send every log record to stderr through loguru as text.

    Tracebacks leave out the values of variables, which can hold secrets.

    Replaces earlier handlers, so calling it again reconfigures logging.
    """
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level,
        diagnose=False,
    )
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)
    for name in FRAMEWORK_LOGGERS:
        framework_logger = logging.getLogger(name)
        framework_logger.handlers.clear()
        framework_logger.propagate = True
