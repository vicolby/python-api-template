"""The logs of a uvicorn server that is told to stop."""

import os
import signal
import subprocess
import sys
from typing import IO

from tests.logs import LOG_FORMAT_VARIABLE
from tests.ports import free_port

STOP_TIMEOUT = 10.0


def wait_for_startup(stderr: IO[str]) -> None:
    """Read the server's logs up to the line that says it is ready."""
    ready = False
    while not ready:
        line = stderr.readline()
        ready = "Application startup complete" in line or not line


def test_the_last_logs_survive_sigterm() -> None:
    """Uvicorn dies of SIGTERM right after it stops, but its logs are out."""
    server = subprocess.Popen(  # noqa: S603
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:create_app",
            "--factory",
            "--port",
            str(free_port()),
        ],
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, LOG_FORMAT_VARIABLE: "json"},
    )
    assert server.stderr
    wait_for_startup(server.stderr)

    server.send_signal(signal.SIGTERM)
    _, logged = server.communicate(timeout=STOP_TIMEOUT)

    assert "Finished server process" in logged
