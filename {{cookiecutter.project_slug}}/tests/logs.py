"""Reading the JSON logs of the app in tests: a pytest plugin."""

import dataclasses
import json
from typing import TYPE_CHECKING, Any, Final

import pytest
from loguru import logger

from app.core.config import get_settings

if TYPE_CHECKING:
    from collections.abc import Iterator

LOG_FORMAT_VARIABLE: Final = "{{ cookiecutter.__env_prefix }}LOG_FORMAT"

type Entries = list[dict[str, Any]]


def flush_logs() -> None:
    """Wait until every queued log record has been written."""
    logger.complete()  # type: ignore[unused-awaitable]


def fail_for(name: str) -> None:
    """Fail on a line that uses the name, as request code might."""
    raise ValueError(len(name))


@dataclasses.dataclass(frozen=True, slots=True)
class JsonLogs:
    """What the app logged as JSON, to be read once the test has run it."""

    capsys: pytest.CaptureFixture[str]

    def __call__(self) -> Entries:
        """Parse every line written to stderr since the last call.

        The queue of records is written out first.
        """
        flush_logs()
        return [
            json.loads(line)
            for line in self.capsys.readouterr().err.splitlines()
        ]


def access_records(entries: Entries) -> Entries:
    """Keep the access records among the logged entries."""
    return [entry for entry in entries if "duration_ms" in entry]


def access_record(entries: Entries) -> dict[str, Any]:
    """Return the access record, which must be the only one logged."""
    records = access_records(entries)
    assert len(records) == 1
    return records[0]


@pytest.fixture(autouse=True)
def _flush_logs() -> Iterator[None]:
    """Write every queued log record before the next test starts."""
    yield
    logger.remove()


@pytest.fixture
def json_logs(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Iterator[JsonLogs]:
    """Make the apps of the test log JSON, and read what they logged.

    A test that serves the app asks for this fixture, and builds the app
    in its own body: pytest swaps the stream that stderr is between a
    fixture and the test, so an app built by a fixture would log to a
    stream the test cannot read.
    """
    monkeypatch.setenv(LOG_FORMAT_VARIABLE, "json")
    get_settings.cache_clear()
    yield JsonLogs(capsys)
    get_settings.cache_clear()
