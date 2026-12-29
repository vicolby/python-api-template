"""Fixtures of the tests of the shared code."""

import functools
import logging
from typing import TYPE_CHECKING, Final

import pytest
from loguru import logger

from app.core.config import get_settings

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

ENV_PREFIX: Final = "{{ cookiecutter.__env_prefix }}"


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


def set_variable(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    setting: str,
) -> None:
    """Set a variable of the settings, for the apps built after it."""
    monkeypatch.setenv(f"{ENV_PREFIX}{name}", setting)
    get_settings.cache_clear()


@pytest.fixture
def configure(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Callable[[str, str], None]]:
    """Set a variable of the settings, for the apps the test then builds."""
    yield functools.partial(set_variable, monkeypatch)
    get_settings.cache_clear()
