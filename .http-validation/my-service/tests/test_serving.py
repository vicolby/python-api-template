"""The app served by a real uvicorn server."""

import contextlib
import threading
import time
from typing import TYPE_CHECKING

import httpx
import uvicorn

from tests.core.probes import REQUEST_ID_HEADER
from tests.logs import access_records

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tests.logs import JsonLogs

POLL_SECONDS = 0.05
STOP_TIMEOUT = 10.0


def start(server: uvicorn.Server) -> threading.Thread:
    """Run the server in a thread, and wait until it accepts requests."""
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started and thread.is_alive():
        time.sleep(POLL_SECONDS)
    return thread


@contextlib.contextmanager
def serving() -> Iterator[str]:
    """Serve the app on a free port with uvicorn's default log config.

    The server has stopped, and so written the last record of every request
    it answered, when the block ends.
    """
    server = uvicorn.Server(
        uvicorn.Config(
            "app.main:create_app",
            factory=True,
            host="127.0.0.1",
            port=0,
        ),
    )
    thread = start(server)
    sockets = server.servers[0].sockets
    port = sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(STOP_TIMEOUT)


def test_a_request_is_logged_once(json_logs: JsonLogs) -> None:
    """Uvicorn's own access log is off, so only the app's record remains."""
    with serving() as url:
        response = httpx.get(f"{url}/health/live")
    entries = json_logs()

    access = access_records(entries)
    assert len(access) == 1
    assert access[0]["request_id"] == response.headers[REQUEST_ID_HEADER]
    assert all(entry["logger"] != "uvicorn.access" for entry in entries)
