"""The real app with routes to log and to fail, for the logging tests."""

from typing import TYPE_CHECKING, Final

from fastapi import APIRouter
from fastapi.testclient import TestClient
from loguru import logger
from starlette.responses import StreamingResponse

from app.main import create_app
from tests.core.page_routes import router as page_router
from tests.core.problem_routes import router as problem_router

if TYPE_CHECKING:
    from collections.abc import Iterator

    from fastapi import FastAPI

REQUEST_ID_HEADER: Final = "X-Request-ID"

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


versioned_things = APIRouter(prefix="/things")
versioned = APIRouter(prefix="/v1")
versioned.include_router(versioned_things)


@versioned_things.get("/{thing_id}")
def read_versioned_thing(thing_id: int) -> dict[str, int]:
    """Answer the thing, from a router included under a version."""
    return {"id": thing_id}


def build_app() -> FastAPI:
    """Build the real app, with the routes of this module."""
    application = create_app()
    application.include_router(router)
    application.include_router(versioned)
    application.include_router(problem_router)
    application.include_router(page_router)
    return application


def serve(root_path: str = "") -> TestClient:
    """Serve the app, answering failures instead of raising them.

    A test calls this itself, after asking for ``json_logs``: pytest swaps
    the stream that stderr is, between a fixture and the test.
    """
    return TestClient(
        build_app(),
        root_path=root_path,
        raise_server_exceptions=False,
    )
