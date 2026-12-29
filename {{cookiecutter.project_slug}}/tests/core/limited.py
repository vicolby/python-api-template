"""An app behind the rate limiter, with a clock the test moves."""

import dataclasses
from typing import TYPE_CHECKING, Final

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.limiter import Policy, WindowStore
from app.core.rate_limit import RateLimitMiddleware

if TYPE_CHECKING:
    from httpx2 import Response

LIMIT: Final = 2
WINDOW: Final = 60
CLIENT: Final = ("203.0.113.1", 50_000)
OTHER_CLIENT: Final = ("203.0.113.2", 50_000)
POLICY: Final = Policy(limit=LIMIT, window=WINDOW, max_clients=100)
THINGS: Final = "/things"
LIVE: Final = "/health/live"
PATHS: Final = (THINGS, LIVE, "/health/ready", "/healthy")


@dataclasses.dataclass(slots=True)
class Clock:
    """The time the limiter is told, which a test moves."""

    now: float = 1000.0

    def __call__(self) -> float:
        """Say what time it is."""
        return self.now


def answer() -> dict[str, str]:
    """Answer ok."""
    return {"status": "ok"}


def build_app(clock: Clock, proxy_header: str | None = None) -> FastAPI:
    """Build an app with a few routes, behind the limiter."""
    application = FastAPI()
    for path in PATHS:
        application.get(path)(answer)
    application.add_middleware(
        RateLimitMiddleware,
        store=WindowStore(POLICY),
        proxy_header=proxy_header,
        clock=clock,
    )
    return application


def client_of(
    application: FastAPI,
    address: tuple[str, int] = CLIENT,
    root_path: str = "",
) -> TestClient:
    """Call the app from an address."""
    return TestClient(application, client=address, root_path=root_path)


def things(client: TestClient) -> Response:
    """Ask for the things."""
    return client.get(THINGS)


def use_up(client: TestClient, path: str = THINGS) -> None:
    """Make the requests the limit allows."""
    for _ in range(LIMIT):
        client.get(path)
