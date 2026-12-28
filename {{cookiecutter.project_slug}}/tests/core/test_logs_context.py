"""The request and trace ids on log records."""

import logging
import re
from typing import TYPE_CHECKING

from loguru import logger
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from app.core.config import Settings
from app.core.logs import configure_logging

if TYPE_CHECKING:
    from tests.logs import JsonLogs

MESSAGE = "something happened"
REQUEST_ID = "req-123"
SETTINGS = Settings(log_format="json")
TRACE_ID = re.compile(r"[0-9a-f]{32}")
SPAN_ID = re.compile(r"[0-9a-f]{16}")


def test_records_carry_the_request_id(json_logs: JsonLogs) -> None:
    """Records logged while a request id is bound carry it, and only then."""
    configure_logging(SETTINGS)

    with logger.contextualize(request_id=REQUEST_ID):
        logger.info(MESSAGE)
        logging.getLogger("some.library").info(MESSAGE)
    logger.info(MESSAGE)

    ids = [entry.get("request_id") for entry in json_logs()]
    assert ids == [REQUEST_ID, REQUEST_ID, None]


def test_records_carry_the_ids_of_the_active_span(
    json_logs: JsonLogs,
) -> None:
    """Inside a span a record has its trace and span ids."""
    configure_logging(SETTINGS)
    tracer = TracerProvider().get_tracer(__name__)

    with tracer.start_as_current_span("work") as span:
        logger.info(MESSAGE)
        context = span.get_span_context()

    entry = json_logs()[0]
    assert TRACE_ID.fullmatch(entry["trace_id"])
    assert SPAN_ID.fullmatch(entry["span_id"])
    assert entry["trace_id"] == trace.format_trace_id(context.trace_id)
    assert entry["span_id"] == trace.format_span_id(context.span_id)


def test_records_outside_a_span_have_no_trace_ids(
    json_logs: JsonLogs,
) -> None:
    """With no span active, no ids are made up."""
    configure_logging(SETTINGS)

    logger.info(MESSAGE)

    entry = json_logs()[0]
    assert "trace_id" not in entry
    assert "span_id" not in entry
