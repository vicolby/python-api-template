"""The real app with routes to log and to fail, for the logging tests."""

from typing import TYPE_CHECKING, Any, Final

from fastapi import APIRouter
from fastapi.testclient import TestClient
from loguru import logger
from starlette.responses import StreamingResponse

from app.main import create_app

if TYPE_CHECKING:
    from collections.abc import Iterator

    from fastapi import FastAPI

REQUEST_ID_HEADER: Final = "X-Request-ID"

type Entries = list[dict[str, Any]]

router = APIRouter()


@router.get("/things/{thing_id}")
def read_thing(thing_id: int) -> dict[str, int]:
    """Log that the thing is read, and answer with it."""
    logger.info("reading a thing")
    return {"id": thing_id}


@router.post("/echo")
def echo() -> dict[str, str]:
    """Answer ok, whatever the caller sent."""
    return {"status": "ok"}


@router.get("/boom")
def boom() -> None:
    """Crash."""
    message = "kaboom"
    raise RuntimeError(message)


def crash_stream() -> Iterator[bytes]:
    """Send part of a response, then crash before it is complete."""
    yield b"partial"
    boom()


@router.get("/stream")
def stream() -> StreamingResponse:
    """Start a successful response before the iterator fails."""
    return StreamingResponse(crash_stream())


def build_app() -> FastAPI:
    """Build the real app, with the routes of this module."""
    application = create_app()
    application.include_router(router)
    return application


def serve() -> TestClient:
    """Serve the app, answering failures instead of raising them.

    A test calls this itself, after asking for ``json_logs``: pytest swaps
    the stream that stderr is, between a fixture and the test.
    """
    return TestClient(build_app(), raise_server_exceptions=False)


def access_records(entries: Entries) -> Entries:
    """Keep the access records among the logged entries."""
    return [entry for entry in entries if "duration_ms" in entry]


def access_record(entries: Entries) -> dict[str, Any]:
    """Return the access record, which must be the only one logged."""
    records = access_records(entries)
    assert len(records) == 1
    return records[0]
