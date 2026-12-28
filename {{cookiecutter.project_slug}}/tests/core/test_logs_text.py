"""Logs as readable text, the default."""

import re
from typing import TYPE_CHECKING

from loguru import logger
from opentelemetry.sdk.trace import TracerProvider

from app.core.config import Settings
from app.core.logs import configure_logging
from tests.logs import flush_logs

if TYPE_CHECKING:
    import pytest

MESSAGE = "something happened"
REQUEST_ID = "req-123"
IDS = re.compile(r"trace_id=[0-9a-f]{32} span_id=[0-9a-f]{16}")


def test_text_is_the_default_format(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Logs are readable text, not JSON, unless the settings ask for JSON."""
    configure_logging(Settings())

    logger.info(MESSAGE)
    flush_logs()

    logged = capsys.readouterr().err
    assert MESSAGE in logged
    assert "INFO" in logged
    assert not logged.startswith("{")


def test_text_shows_the_request_and_trace_ids(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A text record says which request and trace it belongs to."""
    configure_logging(Settings())
    tracer = TracerProvider().get_tracer(__name__)

    with (
        tracer.start_as_current_span("work"),
        logger.contextualize(request_id=REQUEST_ID),
    ):
        logger.info(MESSAGE)
    flush_logs()

    logged = capsys.readouterr().err
    assert f"request_id={REQUEST_ID}" in logged
    assert IDS.search(logged)


def test_text_leaves_out_ids_it_does_not_have(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Outside a request and a span a record shows neither id."""
    configure_logging(Settings())

    logger.info(MESSAGE)
    flush_logs()

    logged = capsys.readouterr().err
    assert "request_id=" not in logged
    assert "trace_id=" not in logged
