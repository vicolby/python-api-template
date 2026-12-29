"""Logs as JSON, one object per line."""

import logging
import re
from typing import TYPE_CHECKING

from loguru import logger

from app.core.config import Settings
from app.core.logs import configure_logging
from tests.logs import fail_for

if TYPE_CHECKING:
    from tests.logs import JsonLogs

MESSAGE = "something happened"
CALLER_NAME = "Ada Lovelace"
ORDER_ID = 7
SETTINGS = Settings(
    log_format="json",
    app_name="shop",
    environment="production",
    app_version="1.2.3",
)
TIMESTAMP = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}\+00:00")


def test_a_record_is_one_object_on_one_line(json_logs: JsonLogs) -> None:
    """Each record has the fields log tools look for, in UTC."""
    configure_logging(SETTINGS)

    logger.info(MESSAGE)
    entry = json_logs()[0]

    assert entry["level"] == "INFO"
    assert entry["message"] == MESSAGE
    assert entry["logger"] == __name__
    assert entry["function"] == "test_a_record_is_one_object_on_one_line"
    assert TIMESTAMP.fullmatch(entry["timestamp"])


def test_a_multiline_message_stays_on_one_line(json_logs: JsonLogs) -> None:
    """A newline in a message cannot forge a second record."""
    configure_logging(SETTINGS)

    logger.warning("first\nsecond")

    entries = json_logs()
    assert len(entries) == 1
    assert entries[0]["message"] == "first\nsecond"


def test_constant_fields_are_on_every_record(json_logs: JsonLogs) -> None:
    """Every record names the service, environment and version."""
    configure_logging(SETTINGS)

    logger.info(MESSAGE)
    logging.getLogger("some.library").warning(MESSAGE)

    assert {
        (entry["service"], entry["environment"], entry["version"])
        for entry in json_logs()
    } == {("shop", "production", "1.2.3")}


def test_bound_fields_join_but_never_replace(json_logs: JsonLogs) -> None:
    """Extra fields join the record, without replacing the core ones."""
    configure_logging(SETTINGS)

    logger.bind(order_id=ORDER_ID, level="forged").info(MESSAGE)

    entry = json_logs()[0]
    assert entry["order_id"] == ORDER_ID
    assert entry["level"] == "INFO"


def test_an_exception_is_a_field_of_its_record(
    json_logs: JsonLogs,
) -> None:
    """The traceback is part of its record, and shows no variable values."""
    configure_logging(SETTINGS)
    try:
        fail_for(CALLER_NAME)
    except ValueError:
        logger.exception(MESSAGE)

    entry = json_logs()[0]
    assert "fail_for" in entry["exception"]
    assert "ValueError" in entry["exception"]
    assert CALLER_NAME not in str(entry)
