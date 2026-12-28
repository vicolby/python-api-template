"""Fixtures of the tests of the shared code."""

import logging
from typing import TYPE_CHECKING

import pytest
from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Iterator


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
