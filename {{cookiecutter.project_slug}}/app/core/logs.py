"""Logging through loguru, with the standard library routed into it."""

import functools
import json
import logging
import sys
import traceback
import types
from datetime import UTC
from typing import TYPE_CHECKING, Final, override

from loguru import logger
from opentelemetry import trace
from sqlalchemy.exc import StatementError

if TYPE_CHECKING:
    from loguru import Record, RecordException

    from app.core.config import Settings

# Loggers that uvicorn gives their own handlers, which would bypass loguru.
FRAMEWORK_LOGGERS = ("uvicorn", "uvicorn.error")
# Uvicorn's access log, which the access record of the app replaces.
ACCESS_LOGGER = "uvicorn.access"

# How a text record shows the extra fields that tie it to its request and
# its trace, when it has them.
CONTEXT_FORMATS: Final = types.MappingProxyType(
    {
        "request_id": " request_id={extra[request_id]}",
        "trace_id": " trace_id={extra[trace_id]}",
        "span_id": " span_id={extra[span_id]}",
        "method": " method={extra[method]}",
        "route": " route={extra[route]}",
        "status": " status={extra[status]}",
        "duration_ms": " duration_ms={extra[duration_ms]}",
    },
)
EXCEPTION_FORMAT: Final = "\n{extra[exception]}"
TEXT_FORMAT: Final = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
    "<level>{message}</level>"
    " service={extra[service]} environment={extra[environment]}"
    " version={extra[version]}"
)


def copy_origin(record: logging.LogRecord, entry: Record) -> None:
    """Make a loguru entry say it was logged where the record was."""
    entry["name"] = record.name
    entry["function"] = record.funcName
    entry["line"] = record.lineno


def add_trace_context(entry: Record) -> None:
    """Give a loguru entry the ids of the span that is active, if any."""
    span_context = trace.get_current_span().get_span_context()
    if span_context.is_valid:
        extra = entry["extra"]
        extra["trace_id"] = trace.format_trace_id(span_context.trace_id)
        extra["span_id"] = trace.format_span_id(span_context.span_id)


def format_exception(exception: RecordException | None) -> str:
    """Keep database error types and locations without values or chains."""
    if exception is None:
        return ""
    if isinstance(exception.value, StatementError):
        locations = "".join(
            f'  File "{frame.filename}", line {frame.lineno}, in {frame.name}\n'
            for frame in traceback.extract_tb(exception.traceback)
        )
        return (
            f"Traceback (most recent call last):\n{locations}"
            f"{type(exception.value).__name__}\n"
        )
    return "".join(traceback.format_exception(*exception))


def text_format(entry: Record) -> str:
    """Lay out a record as one readable line, then its traceback if any."""
    extra = entry["extra"]
    extra["exception"] = format_exception(entry["exception"])
    context = "".join(
        template
        for field, template in CONTEXT_FORMATS.items()
        if field in extra
    )
    return f"{TEXT_FORMAT}{context}{EXCEPTION_FORMAT}"


def json_format(entry: Record) -> str:
    """Lay out a record as one JSON object on one line.

    The fields of the record come after its extra fields, so that nothing
    bound to a record replaces them.
    """
    extra = entry["extra"]
    fields = {
        **extra,
        "timestamp": entry["time"]
        .astimezone(UTC)
        .isoformat(timespec="milliseconds"),
        "level": entry["level"].name,
        "message": entry["message"],
        "logger": entry["name"],
        "function": entry["function"],
        "line": entry["line"],
    }
    if entry["exception"] is not None:
        fields["exception"] = format_exception(entry["exception"])
    extra["json"] = json.dumps(fields, default=str)
    return "{extra[json]}\n"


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


def configure_logging(settings: Settings, *, enqueue: bool = True) -> None:
    """Send every log record to stderr through loguru.

    Records are text, or one JSON object per line with
    ``settings.log_format`` set to ``json``. Each carries the service name,
    environment and version, the request id while a request is served, and
    the trace and span ids while a span is active. Records are queued and
    written by another thread, so logging does not block async code, unless
    ``enqueue`` is false.

    Tracebacks leave out the values of variables, which can hold secrets.

    Replaces earlier handlers, so calling it again reconfigures logging.
    """
    logger.remove()
    logger.configure(
        extra={
            "service": settings.app_name,
            "environment": settings.environment,
            "version": settings.app_version,
        },
        patcher=add_trace_context,
    )
    logger.add(
        sys.stderr,
        level=settings.log_level,
        format=json_format if settings.log_format == "json" else text_format,
        diagnose=False,
        enqueue=enqueue,
    )
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)
    for name in FRAMEWORK_LOGGERS:
        framework_logger = logging.getLogger(name)
        framework_logger.handlers.clear()
        framework_logger.propagate = True
    access_logger = logging.getLogger(ACCESS_LOGGER)
    access_logger.handlers.clear()
    access_logger.propagate = False


def drain_logging(settings: Settings) -> None:
    """Write every queued record, then write the later ones directly.

    The queue is lost when the process ends without running its exit
    handlers, as it does when uvicorn re-raises SIGTERM after shutting down.
    Draining it when the application stops, and logging directly from then
    on, keeps the last records, such as uvicorn's own shutdown messages.
    """
    configure_logging(settings, enqueue=False)
