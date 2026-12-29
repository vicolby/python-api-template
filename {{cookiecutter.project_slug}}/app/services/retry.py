"""When and how a client asks an external service again.

A request that fails for a reason that may pass, a network failure, a
timeout or a 5xx answer, is made again with capped exponential backoff and
additive jitter. Any other answer, a 4xx included, is final: asking again
would not change it.
"""

from typing import TYPE_CHECKING, Final

import httpx
import tenacity
from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

DEFAULT_ATTEMPTS: Final = 3
DEFAULT_BACKOFF: Final = 0.2
# No pause between attempts is longer than this, however many there are.
MAX_BACKOFF: Final = 5.0


def is_transient(error: BaseException) -> bool:
    """Tell a failure that may pass, as a timeout or a 5xx, from the rest."""
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.is_server_error
    return isinstance(error, httpx.TransportError)


def log_retry(state: tenacity.RetryCallState) -> None:
    """Log a failed attempt by its type: its message may name a host."""
    outcome = state.outcome
    error = outcome.exception() if outcome else None
    logger.bind(
        attempt=state.attempt_number,
        cause=type(error).__name__,
        delay=state.upcoming_sleep,
    ).warning("The request failed, trying again")


def retrying(
    *,
    attempts: int,
    backoff: float,
    sleep: Callable[[float], Awaitable[None]],
) -> tenacity.AsyncRetrying:
    """Retry transient failures, at most ``attempts`` times in all.

    The base delay starts at ``backoff`` seconds and doubles each time.
    Up to ``backoff`` seconds of jitter are added independently to each
    delay, then the pause is capped at ``MAX_BACKOFF``. This keeps clients
    that failed together from returning together. The last failure is
    raised as it was. ``sleep`` is how the pause is waited for.
    """
    return tenacity.AsyncRetrying(
        retry=tenacity.retry_if_exception(is_transient),
        stop=tenacity.stop_after_attempt(attempts),
        wait=tenacity.wait_exponential_jitter(
            multiplier=backoff,
            max=MAX_BACKOFF,
            jitter=backoff,
        ),
        before_sleep=log_retry,
        sleep=sleep,
        reraise=True,
    )
